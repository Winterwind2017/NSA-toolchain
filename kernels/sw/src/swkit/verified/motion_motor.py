"""在新建运动算例里加旋转马达，并用零件朝向读回角速度。

动画算例里 ConstantSpeedMotor 的数字是 rad/s。本机 Motion 分析算出来的
GetAngularVelocity 仍是 0，所以角速度只认两次 SetTime 之间的旋转角。
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.com import val
from ._common import com_doc, faces_of, wrap

SW_ROTARY_MOTOR = 78
SW_MATE_COINCIDENT = 0
SW_MATE_CONCENTRIC = 1
SW_ADD_MATE_OK = 1
ANGLE_TOL_DEG = 2.0


def _result() -> Dict[str, Any]:
    return {
        "ok": False,
        "tool": "sw_rotary_motor",
        "api": "CreateMotionStudy + ConstantSpeedMotor + Transform2",
        "status": "unverified",
        "detail": {},
        "checks": {},
    }


def rotation_deg(before: Sequence[float], after: Sequence[float]) -> float:
    """两个旋转矩阵之间的转角，范围 0 到 180 度。"""
    rel = [sum(after[i * 3 + k] * before[j * 3 + k] for k in range(3))
           for i in range(3) for j in range(3)]
    cosine = max(-1.0, min(1.0, (rel[0] + rel[4] + rel[8] - 1.0) / 2.0))
    return math.degrees(math.acos(cosine))


def sample_times(speed_rad_s: float, duration: float) -> List[float]:
    """取样停在 180° 以内，trace 转角才不会折返。"""
    if speed_rad_s <= 0 or duration <= 0:
        return []
    limit = min(float(duration), 0.9 * math.pi / float(speed_rad_s), 1.0)
    if limit < 0.05:
        return []
    return [0.0, limit / 2.0, limit]


def judge_rotary(before: Sequence[str], after: Sequence[str], motor_name: str,
                 motor_type: int, speed_rad_s: float,
                 samples: Sequence[Tuple[float, float, float]],
                 fresh: bool) -> Dict[str, bool]:
    """samples 是 (秒, 相对转角°, 旋转矩阵 R22)。角速度只从转角来。"""
    new_names = [name for name in after if name not in set(before)]
    spinning = False
    axis_held = False
    if speed_rad_s > 0 and samples:
        spinning = True
        axis_held = True
        for time_s, angle, r22 in samples:
            if abs(float(r22) - 1.0) > 0.02:
                axis_held = False
            expected = math.degrees(float(speed_rad_s) * float(time_s))
            if expected > 170.0 or abs(float(angle) - expected) > ANGLE_TOL_DEG:
                spinning = False
    return {
        "new_study": bool(new_names) and list(before) != list(after),
        "rotary_motor": bool(motor_name) and int(motor_type) == 1,
        "fresh_result": bool(fresh),
        "angular_velocity": spinning and axis_held,
    }


def _names(manager: Any) -> List[str]:
    raw = manager.GetMotionStudyNames() or []
    if isinstance(raw, str):
        return [raw]
    return [str(item) for item in list(raw)]


def _cylinder(comp: Any) -> Optional[Any]:
    for body in list(comp.GetBodies2(0) or []):
        for face in faces_of(body):
            surf = val(wrap(face), "GetSurface")
            if surf is not None and bool(val(surf, "IsCylinder")):
                return face
    return None


def _planar(comp: Any) -> List[Tuple[float, Any]]:
    found = []
    for body in list(comp.GetBodies2(0) or []):
        for face in faces_of(body):
            normal = list(val(wrap(face), "Normal") or [])
            box = list(val(wrap(face), "GetBox") or [])
            if len(normal) < 3 or len(box) < 6 or abs(float(normal[2])) < 0.9:
                continue
            mid = (float(box[2]) + float(box[5])) / 2.0
            found.append((mid, face))
    return found


def _closest_ends(stand: Any, rotor: Any) -> Tuple[Optional[Any], Optional[Any]]:
    best = None
    gap = 1e9
    for stand_z, stand_face in _planar(stand):
        for rotor_z, rotor_face in _planar(rotor):
            if abs(stand_z - rotor_z) < gap:
                gap = abs(stand_z - rotor_z)
                best = (stand_face, rotor_face)
    if best is None:
        return None, None
    return best


def _selected(doc: Any, md: Any, sw: Any, target: Any, kind: Any) -> Any:
    doc.ClearSelection2(True)
    target.Select2(False, 0)
    return md.SelectionManager.GetSelectedObject6(1, -1).QueryInterface(kind)


def _mate(doc: Any, first: Any, second: Any, mate_type: int) -> int:
    import pythoncom
    import win32com.client
    doc.ClearSelection2(True)
    first.Select2(False, 1)
    second.Select2(True, 1)
    err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    doc.AddMate3(mate_type, 0, False, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, False, err)
    return int(err.value)


def _set_fixed(doc: Any, comp: Any, fixed: bool) -> None:
    doc.ClearSelection2(True)
    comp.Select2(False, 0)
    if bool(val(comp, "IsFixed")) != fixed:
        if fixed:
            doc.FixComponent()
        else:
            doc.UnfixComponent()
    doc.ClearSelection2(True)


def _pair(doc: Any) -> Tuple[Optional[Any], Optional[Any]]:
    comps = [comp for comp in list(doc.GetComponents(False) or []) if _cylinder(comp) is not None]
    if len(comps) < 2:
        return None, None
    fixed = [comp for comp in comps if bool(val(comp, "IsFixed"))]
    floating = [comp for comp in comps if not bool(val(comp, "IsFixed"))]
    stand = fixed[0] if fixed else comps[0]
    rotor = next((comp for comp in floating if comp is not stand), None)
    if rotor is None:
        rotor = next((comp for comp in comps if comp is not stand), None)
    return stand, rotor


def create_rotary_motor(doc: Any, speed_rad_s: float = 2.0, duration: float = 4.0) -> Dict[str, Any]:
    """当前装配体里新建算例，静止圆柱作轴，浮动圆柱作转子。"""
    out = _result()
    if speed_rad_s <= 0:
        out["detail"]["error"] = "角速度必须大于 0，单位是 rad/s"
        return out
    times = sample_times(speed_rad_s, duration)
    if not times:
        out["detail"]["error"] = "时长太短，转角无法取样"
        return out
    stand, rotor = _pair(doc)
    if stand is None or rotor is None:
        out["detail"]["error"] = "需要两个带圆柱面的零件，一个固定、一个浮动"
        return out
    stand_cyl = _cylinder(stand)
    rotor_cyl = _cylinder(rotor)
    stand_end, rotor_end = _closest_ends(stand, rotor)
    if stand_cyl is None or rotor_cyl is None or stand_end is None or rotor_end is None:
        out["detail"]["error"] = "没有找到圆柱面或端面"
        return out
    _set_fixed(doc, stand, True)
    _set_fixed(doc, rotor, False)
    out["detail"]["mates"] = {
        "concentric": _mate(doc, stand_cyl, rotor_cyl, SW_MATE_CONCENTRIC),
        "axial": _mate(doc, stand_end, rotor_end, SW_MATE_COINCIDENT),
    }
    import comtypes.gen.SwMotionStudy as motion
    sw, md = com_doc()
    direction = _selected(doc, md, sw, stand_cyl, sw.IFace2)
    location = _selected(doc, md, sw, rotor_cyl, sw.IFace2)
    stand_ct = _selected(doc, md, sw, stand, sw.IComponent2)
    rotor_ct = _selected(doc, md, sw, rotor, sw.IComponent2)
    manager = md.Extension.GetMotionStudyManager().QueryInterface(motion.IMotionStudyManager)
    before = _names(manager)
    study = manager.CreateMotionStudy().QueryInterface(motion.IMotionStudy)
    after = _names(manager)
    study.Activate()
    study.StudyType = 1
    motor = study.CreateDefinition(SW_ROTARY_MOTOR).QueryInterface(sw.ISimulationMotorFeatureData)
    motor.DirectionReference = direction
    motor.ConstantSpeedMotor(float(speed_rad_s))
    motor.RelativeComponent = stand_ct
    motor.Location = location
    motor.LoadReferences = (location,)
    feature = study.CreateFeature(motor)
    study.StudyType = 1
    study.SetDuration(float(duration))
    study.Calculate()
    origin = None
    samples: List[Tuple[float, float, float]] = []
    for time_s in times:
        study.SetTime(float(time_s))
        data = list(rotor_ct.Transform2.ArrayData)
        if origin is None:
            origin = data[:9]
        samples.append((float(time_s), round(rotation_deg(origin, data[:9]), 2), float(data[8])))
    fresh = False
    fresh_index = None
    for index in (1, 4):
        try:
            result = study.GetResults(index).QueryInterface(motion.IMotionStudyResults)
            if not bool(result.IsOutOfDate()):
                fresh = True
                fresh_index = index
                break
        except Exception:  # noqa: BLE001
            continue
    motor_name = "" if feature is None else str(val(feature, "Name") or "")
    motor_type = int(val(motor, "MotorType") or 0)
    checks = judge_rotary(before, after, motor_name, motor_type, speed_rad_s, samples, fresh)
    out["checks"] = checks
    out["detail"].update({
        "studies_before": before,
        "studies_after": after,
        "motor": motor_name,
        "motor_type": motor_type,
        "speed_rad_s": float(speed_rad_s),
        "samples": [{"t": t, "deg": angle, "r22": round(r22, 4)} for t, angle, r22 in samples],
        "fresh_index": fresh_index,
        "unit": "rad/s",
    })
    out["ok"] = all(checks.values())
    if out["ok"]:
        out["status"] = "verified"
    return out
