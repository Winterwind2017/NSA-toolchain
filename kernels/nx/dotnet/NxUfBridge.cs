// NxUfBridge.cs — Managed .NET NXOpen.UF Bridge for nxkit (compiled with Windows .NET 4.x csc.exe)
// Invoked via: <UGII_BASE_DIR>\NXBIN\run_dotnet_nxopen.exe NxUfBridge.dll <request.json> <response.json>
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;
using NXOpen;
using NXOpen.UF;

public class NxUfBridge
{
    public static int Main(string[] args)
    {
        if (args == null || args.Length < 2)
        {
            Console.Error.WriteLine("Usage: NxUfBridge <request.json> <response.json>");
            return 2;
        }
        string reqPath = args[0];
        string respPath = args[1];
        var ser = new JavaScriptSerializer { MaxJsonLength = 16 * 1024 * 1024 };
        var result = new Dictionary<string, object>();
        try
        {
            string raw = File.ReadAllText(reqPath, Encoding.UTF8);
            var req = ser.Deserialize<Dictionary<string, object>>(raw);
            string op = req.ContainsKey("op") ? Convert.ToString(req["op"]) : "";
            var p = req.ContainsKey("params") && req["params"] is Dictionary<string, object>
                ? (Dictionary<string, object>)req["params"]
                : new Dictionary<string, object>();

            UFSession uf = UFSession.GetUFSession();
            Session sess = Session.GetSession();

            switch (op)
            {
                case "ping":
                    result["ok"] = true;
                    result["reads"] = OpPing(uf, sess);
                    break;
                case "uf_modl_block":
                    result["ok"] = true;
                    result["reads"] = OpModlBlock(uf, p);
                    break;
                case "uf_clone_assembly":
                    result["ok"] = true;
                    result["reads"] = OpCloneAssembly(uf, p);
                    break;
                case "uf_part_inspect":
                    result["ok"] = true;
                    result["reads"] = OpPartInspect(uf, p);
                    break;
                default:
                    result["ok"] = false;
                    result["error"] = "Unknown UF op: " + op;
                    break;
            }
        }
        catch (Exception ex)
        {
            result["ok"] = false;
            result["error"] = ex.GetType().FullName + ": " + ex.Message;
            result["stack"] = ex.StackTrace;
        }
        File.WriteAllText(respPath, ser.Serialize(result), new UTF8Encoding(false));
        return (result.ContainsKey("ok") && (bool)result["ok"]) ? 0 : 1;
    }

    public static int GetUnloadOption(string dummy)
    {
        return (int)Session.LibraryUnloadOption.Immediately;
    }

    private static double GetDouble(Dictionary<string, object> p, string key, double def)
    {
        if (!p.ContainsKey(key) || p[key] == null) return def;
        return Convert.ToDouble(p[key]);
    }

    private static string GetString(Dictionary<string, object> p, string key, string def)
    {
        if (!p.ContainsKey(key) || p[key] == null) return def;
        return Convert.ToString(p[key]);
    }

    private static Dictionary<string, object> OpPing(UFSession uf, Session sess)
    {
        string release = "";
        try { uf.UF.GetRelease(out release); } catch { release = Environment.GetEnvironmentVariable("UGII_BASE_DIR") ?? "NX"; }
        return new Dictionary<string, object>
        {
            { "bridge", "NxUfBridge.NET" },
            { "nx_release", release },
            { "uf_available", true },
            { "clr_version", Environment.Version.ToString() }
        };
    }

    private static Dictionary<string, object> OpModlBlock(UFSession uf, Dictionary<string, object> p)
    {
        string outPath = GetString(p, "output_path", "");
        if (string.IsNullOrEmpty(outPath))
            throw new ArgumentException("output_path is required");
        if (File.Exists(outPath)) File.Delete(outPath);
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(outPath)));

        double l = GetDouble(p, "length", 100.0);
        double w = GetDouble(p, "width", 50.0);
        double h = GetDouble(p, "height", 20.0);

        Tag partTag;
        uf.Part.New(outPath, 1 /* MM */, out partTag); // UF_PART_METRIC = 1
        double[] origin = new double[] { 0.0, 0.0, 0.0 };
        string[] edgeLens = new string[] { l.ToString("G"), w.ToString("G"), h.ToString("G") };
        Tag blkFeatTag;
        uf.Modl.CreateBlock1(FeatureSigns.Nullsign, origin, edgeLens, out blkFeatTag);

        Tag bodyTag;
        uf.Modl.AskFeatBody(blkFeatTag, out bodyTag);
        Tag[] faces;
        uf.Modl.AskBodyFaces(bodyTag, out faces);
        Tag[] edges;
        uf.Modl.AskBodyEdges(bodyTag, out edges);

        double[] accVal = new double[] { 0.99, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 };
        double[] massProps = new double[47];
        double[] stats = new double[13];
        uf.Modl.AskMassProps3d(new Tag[] { bodyTag }, 1, 1 /* solid */, 4 /* mm */, 1.0, 1, accVal, massProps, stats);

        // units=4 返回 kg 与 m，统一换算为 mm² / mm³ / mm
        double areaMm2 = massProps[0] * 1e6;
        double volMm3 = massProps[1] * 1e9;
        double[] centroidMm = new double[] {
            Math.Round(massProps[3] * 1e3, 4),
            Math.Round(massProps[4] * 1e3, 4),
            Math.Round(massProps[5] * 1e3, 4)
        };

        uf.Part.Save();
        uf.Part.CloseAll();

        long fileBytes = File.Exists(outPath) ? new FileInfo(outPath).Length : 0;
        return new Dictionary<string, object>
        {
            { "output_path", outPath },
            { "saved_bytes", fileBytes },
            { "faces", faces != null ? faces.Length : 0 },
            { "edges", edges != null ? edges.Length : 0 },
            { "area_mm2", Math.Round(areaMm2, 4) },
            { "volume_mm3", Math.Round(volMm3, 4) },
            { "centroid", centroidMm },
            { "uf_engine", "NXOpen.UF.UFModl.CreateBlock1" }
        };
    }

    private static Dictionary<string, object> OpCloneAssembly(UFSession uf, Dictionary<string, object> p)
    {
        string sourceAsm = GetString(p, "source_assembly", "");
        string outDir = GetString(p, "output_dir", "");
        string prefix = GetString(p, "prefix", "CLONE_");
        if (string.IsNullOrEmpty(sourceAsm) || !File.Exists(sourceAsm))
            throw new FileNotFoundException("source_assembly not found: " + sourceAsm);
        if (string.IsNullOrEmpty(outDir))
            throw new ArgumentException("output_dir is required");
        Directory.CreateDirectory(outDir);

        UFClone clone = uf.Clone;
        clone.Initialise(UFClone.OperationClass.CloneOperation);
        try
        {
            clone.SetDefAction(UFClone.Action.Clone);
            clone.SetDefDirectory(outDir);
            clone.SetDefNaming(UFClone.NamingTechnique.NamingRule);

            UFClone.NamingFailures namingFails;
            clone.InitNamingFailures(out namingFails);

            UFClone.NameRuleDef rule = new UFClone.NameRuleDef();
            rule.type = UFClone.NameRuleType.AppendString;
            rule.base_string = "";
            rule.new_string = prefix;
            if (GetString(p, "rule_mode", "prefix").ToLowerInvariant() == "prefix")
            {
                rule.type = UFClone.NameRuleType.PrependString;
            }
            clone.SetNameRule(ref rule, ref namingFails);

            UFPart.LoadStatus loadStatus;
            clone.AddAssembly(sourceAsm, out loadStatus);
            clone.PerformClone(ref namingFails);

            string[] clonedFiles = Directory.GetFiles(outDir, "*.prt", SearchOption.TopDirectoryOnly);
            var names = new List<string>();
            foreach (var f in clonedFiles) names.Add(Path.GetFileName(f));
            names.Sort(StringComparer.OrdinalIgnoreCase);

            return new Dictionary<string, object>
            {
                { "source_assembly", sourceAsm },
                { "output_dir", outDir },
                { "prefix", prefix },
                { "cloned_count", names.Count },
                { "cloned_files", names },
                { "naming_failures", namingFails.n_failures },
                { "uf_engine", "NXOpen.UF.UFClone" }
            };
        }
        finally
        {
            clone.Terminate();
            uf.Part.CloseAll();
        }
    }

    private static Dictionary<string, object> OpPartInspect(UFSession uf, Dictionary<string, object> p)
    {
        string partPath = GetString(p, "part_path", "");
        if (string.IsNullOrEmpty(partPath) || !File.Exists(partPath))
            throw new FileNotFoundException("part_path not found: " + partPath);

        Tag partTag;
        UFPart.LoadStatus loadStatus;
        uf.Part.Open(partPath, out partTag, out loadStatus);
        try
        {
            var solids = new List<Tag>();
            Tag obj = Tag.Null;
            int guard = 0;
            uf.Obj.CycleObjsInPart(partTag, UFConstants.UF_solid_type, ref obj);
            while (obj != Tag.Null && guard++ < 100000)
            {
                int type, subtype;
                uf.Obj.AskTypeAndSubtype(obj, out type, out subtype);
                if (subtype == UFConstants.UF_solid_body_subtype)
                {
                    int bodyType;
                    uf.Modl.AskBodyType(obj, out bodyType);
                    if (bodyType == UFConstants.UF_MODL_SOLID_BODY)
                        solids.Add(obj);
                }
                uf.Obj.CycleObjsInPart(partTag, UFConstants.UF_solid_type, ref obj);
            }

            int totalFaces = 0, totalEdges = 0;
            foreach (var b in solids)
            {
                Tag[] fs, es;
                uf.Modl.AskBodyFaces(b, out fs);
                uf.Modl.AskBodyEdges(b, out es);
                totalFaces += (fs != null ? fs.Length : 0);
                totalEdges += (es != null ? es.Length : 0);
            }

            double vol = 0.0, area = 0.0;
            if (solids.Count > 0)
            {
                double[] accVal = new double[] { 0.99, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 };
                double[] massProps = new double[47];
                double[] stats = new double[13];
                uf.Modl.AskMassProps3d(solids.ToArray(), solids.Count, 1, 4, 1.0, 1, accVal, massProps, stats);
                area = Math.Round(massProps[0] * 1e6, 4);
                vol = Math.Round(massProps[1] * 1e9, 4);
            }

            int draftCount = 0;
            obj = Tag.Null;
            guard = 0;
            uf.Obj.CycleObjsInPart(partTag, UFConstants.UF_drafting_entity_type, ref obj);
            while (obj != Tag.Null && guard++ < 100000)
            {
                draftCount++;
                uf.Obj.CycleObjsInPart(partTag, UFConstants.UF_drafting_entity_type, ref obj);
            }

            return new Dictionary<string, object>
            {
                { "part_path", partPath },
                { "solid_count", solids.Count },
                { "faces", totalFaces },
                { "edges", totalEdges },
                { "volume_mm3", vol },
                { "area_mm2", area },
                { "drafting_entities", draftCount },
                { "uf_engine", "NXOpen.UF.UFObj+UFModl" }
            };
        }
        finally
        {
            uf.Part.CloseAll();
        }
    }
}
