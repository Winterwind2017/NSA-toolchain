using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;
using SolidWorks.Interop.swpublished;

[assembly: AssemblyTitle("Nsa.SwAddin")]
[assembly: AssemblyDescription("NSA SolidWorks In-Process Add-in")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]
[assembly: ComVisible(false)]

namespace Nsa.SwAddin
{
    [ComVisible(true)]
    [Guid("7B4E2A91-6C38-4F10-9D52-8A1C4E73B205")]
    [ProgId("Nsa.SwAddin.NsaAddin")]
    [ClassInterface(ClassInterfaceType.AutoDual)]
    public sealed class NsaAddin : ISwAddin
    {
        public const string AddinGuid = "{7B4E2A91-6C38-4F10-9D52-8A1C4E73B205}";
        private const int CommandGroupUserId = 17017;

        private ISldWorks _swApp;
        private ICommandManager _cmdMgr;
        private ICommandGroup _cmdGroup;
        private ITaskpaneView _taskPane;
        private NsaTaskPaneControl _taskPaneControl;
        private IPropertyManagerPage2 _pmPage;
        private NsaPropertyPageHandler _pmHandler;

        private int _cookie;
        private bool _connected;
        private bool _callbackBound;
        private string _swRevision = string.Empty;
        private int _cmdGroupError = -1;
        private bool _cmdGroupActivated;
        private readonly List<int> _commandIds = new List<int>();
        private readonly List<string> _commandNames = new List<string>();
        private bool _taskPaneCreated;
        private bool _taskPaneHandleAttached;
        private bool _taskPaneShown;
        private bool _propertyPageCreated;
        private int _propertyPageCreateError = -1;
        private int _propertyPageShowCode = -1;
        private bool _propertyPageShown;
        private string _lastError = string.Empty;

        public bool ConnectToSW(object ThisSW, int Cookie)
        {
            _lastError = string.Empty;
            try
            {
                _swApp = (ISldWorks)ThisSW;
                _cookie = Cookie;
                _connected = true;
                _swRevision = _swApp.RevisionNumber() ?? string.Empty;
                _callbackBound = _swApp.SetAddinCallbackInfo2(0, this, _cookie);

                RegisterCommands();
                CreateTaskPane();
                UpdateTaskPaneLabel();
                WriteStatusSnapshot();
                return true;
            }
            catch (Exception ex)
            {
                _lastError = ex.GetType().Name + ": " + ex.Message;
                WriteStatusSnapshot();
                return false;
            }
        }

        public bool DisconnectFromSW()
        {
            try
            {
                if (_pmPage != null && _pmHandler != null && _pmHandler.IsOpen)
                {
                    try { _pmPage.Close(true); } catch { }
                }
                if (_cmdMgr != null)
                {
                    try { _cmdMgr.RemoveCommandGroup2(CommandGroupUserId, false); } catch { }
                }
                if (_taskPane != null)
                {
                    try { _taskPane.DeleteView(); } catch { }
                }
                if (_taskPaneControl != null)
                {
                    try { _taskPaneControl.Dispose(); } catch { }
                }
            }
            finally
            {
                _connected = false;
                _pmPage = null;
                _cmdGroup = null;
                _cmdMgr = null;
                _taskPane = null;
                _taskPaneControl = null;
                _swApp = null;
                WriteStatusSnapshot();
            }
            return true;
        }

        private void RegisterCommands()
        {
            _commandIds.Clear();
            _commandNames.Clear();
            _cmdMgr = _swApp.GetCommandManager(_cookie);
            if (_cmdMgr == null)
            {
                _lastError = "GetCommandManager 返回空";
                return;
            }

            try
            {
                _cmdMgr.RemoveCommandGroup2(CommandGroupUserId, false);
            }
            catch
            {
            }

            int errors = 0;
            _cmdGroup = _cmdMgr.CreateCommandGroup2(
                CommandGroupUserId,
                "NSA 工具",
                "NSA 进程内插件命令组",
                "NSA 进程内插件命令",
                -1,
                true,
                ref errors);
            _cmdGroupError = errors;
            if (_cmdGroup == null)
            {
                _lastError = "CreateCommandGroup2 返回空，错误码=" + errors;
                return;
            }

            int itemType = (int)(swCommandItemType_e.swMenuItem | swCommandItemType_e.swToolbarItem);
            int idx0 = _cmdGroup.AddCommandItem2(
                "打开任务窗格", -1, "显示 NSA 任务窗格", "打开任务窗格", 0,
                "ShowTaskPane", "EnableAlways", 1, itemType);
            int idx1 = _cmdGroup.AddCommandItem2(
                "打开属性页", -1, "打开 NSA 参数属性页", "打开属性页", 1,
                "ShowPropertyPage", "EnableWithDoc", 2, itemType);
            int idx2 = _cmdGroup.AddCommandItem2(
                "刷新插件状态", -1, "刷新 NSA 插件状态快照", "刷新插件状态", 2,
                "RefreshStatus", "EnableAlways", 3, itemType);

            _cmdGroup.HasToolbar = true;
            _cmdGroup.HasMenu = true;
            _cmdGroupActivated = _cmdGroup.Activate();

            int[] indices = new int[] { idx0, idx1, idx2 };
            string[] names = new string[] { "打开任务窗格", "打开属性页", "刷新插件状态" };
            for (int i = 0; i < indices.Length; i++)
            {
                if (indices[i] >= 0)
                {
                    int cmdId = _cmdGroup.get_CommandID(indices[i]);
                    _commandIds.Add(cmdId);
                    _commandNames.Add(names[i]);
                }
            }
        }

        private void CreateTaskPane()
        {
            _taskPaneCreated = false;
            _taskPaneHandleAttached = false;
            _taskPane = _swApp.CreateTaskpaneView2(string.Empty, "NSA 工具箱");
            if (_taskPane == null)
            {
                _lastError = "CreateTaskpaneView2 返回空";
                return;
            }
            _taskPaneCreated = true;

            _taskPaneControl = new NsaTaskPaneControl();
            _taskPaneControl.OpenPropertyPageRequested += delegate { ShowPropertyPage(); };
            _taskPaneControl.RefreshRequested += delegate { RefreshStatus(); };
            IntPtr hwnd = _taskPaneControl.Handle;
            _taskPaneHandleAttached = _taskPane.DisplayWindowFromHandlex64(hwnd.ToInt64());
        }

        private bool EnsurePropertyPage()
        {
            if (_swApp == null)
            {
                return false;
            }
            if (_pmPage != null)
            {
                return true;
            }
            _pmHandler = new NsaPropertyPageHandler(delegate { WriteStatusSnapshot(); });
            int options = (int)(
                swPropertyManagerPageOptions_e.swPropertyManagerOptions_OkayButton |
                swPropertyManagerPageOptions_e.swPropertyManagerOptions_CancelButton);
            int err = 0;
            _pmPage = _swApp.ICreatePropertyManagerPage("NSA 参数属性页", options, _pmHandler, ref err);
            _propertyPageCreateError = err;
            _propertyPageCreated = (_pmPage != null);
            if (!_propertyPageCreated)
            {
                _lastError = "ICreatePropertyManagerPage 失败，错误码=" + err;
                return false;
            }

            int groupOpts = (int)(
                swAddGroupBoxOptions_e.swGroupBoxOptions_Expanded |
                swAddGroupBoxOptions_e.swGroupBoxOptions_Visible);
            IPropertyManagerPageGroup group = _pmPage.IAddGroupBox(100, "NSA 进程内参数", groupOpts);
            if (group != null)
            {
                short alignLeft = (short)swPropertyManagerPageControlLeftAlign_e.swControlAlign_LeftEdge;
                int ctrlOpts = (int)(
                    swAddControlOptions_e.swControlOptions_Enabled |
                    swAddControlOptions_e.swControlOptions_Visible);
                group.AddControl2(
                    101,
                    (short)swPropertyManagerPageControlType_e.swControlType_Label,
                    "已连接 SolidWorks 进程内插件",
                    alignLeft,
                    ctrlOpts,
                    "NSA 状态提示");
                object boxObj = group.AddControl2(
                    102,
                    (short)swPropertyManagerPageControlType_e.swControlType_Textbox,
                    "NSA-2025",
                    alignLeft,
                    ctrlOpts,
                    "参数输入示例");
                IPropertyManagerPageTextbox tb = boxObj as IPropertyManagerPageTextbox;
                if (tb != null)
                {
                    tb.Text = "NSA-2025";
                }
            }
            return true;
        }

        public bool ShowTaskPane()
        {
            if (_taskPane == null)
            {
                return false;
            }
            bool shown = _taskPane.ShowView();
            _taskPaneShown = _taskPaneShown || shown;
            UpdateTaskPaneLabel();
            WriteStatusSnapshot();
            return shown;
        }

        public bool ShowPropertyPage()
        {
            try
            {
                if (!EnsurePropertyPage())
                {
                    WriteStatusSnapshot();
                    return false;
                }
                _propertyPageShowCode = _pmPage.Show2(0);
                // swPropertyManagerPageStatus_Okay == 0
                bool ok = (_propertyPageShowCode == 0);
                _propertyPageShown = _propertyPageShown || ok;
                UpdateTaskPaneLabel();
                WriteStatusSnapshot();
                return ok;
            }
            catch (Exception ex)
            {
                _lastError = "ShowPropertyPage: " + ex.Message;
                WriteStatusSnapshot();
                return false;
            }
        }

        public bool ClosePropertyPage(bool cancel)
        {
            if (_pmPage == null)
            {
                return false;
            }
            try
            {
                _pmPage.Close(cancel);
                WriteStatusSnapshot();
                return true;
            }
            catch (Exception ex)
            {
                _lastError = "ClosePropertyPage: " + ex.Message;
                WriteStatusSnapshot();
                return false;
            }
        }

        public void RefreshStatus()
        {
            UpdateTaskPaneLabel();
            WriteStatusSnapshot();
        }

        public int EnableAlways()
        {
            return 1;
        }

        public int EnableWithDoc()
        {
            return (_swApp != null && _swApp.ActiveDoc != null) ? 1 : 0;
        }

        public string Ping()
        {
            return "NSA_ADDIN_OK:" + Process.GetCurrentProcess().Id;
        }

        public string GetStatusJson()
        {
            Dictionary<string, object> payload = BuildStatusDictionary();
            JavaScriptSerializer serializer = new JavaScriptSerializer();
            return serializer.Serialize(payload);
        }

        private Dictionary<string, object> BuildStatusDictionary()
        {
            Dictionary<string, object> d = new Dictionary<string, object>();
            d["addin_guid"] = AddinGuid;
            d["connected"] = _connected;
            d["cookie"] = _cookie;
            d["callback_bound"] = _callbackBound;
            d["in_process_pid"] = Process.GetCurrentProcess().Id;
            d["process_name"] = Process.GetCurrentProcess().ProcessName;
            d["sw_revision"] = _swRevision;
            d["assembly_location"] = Assembly.GetExecutingAssembly().Location;
            d["command_group_id"] = CommandGroupUserId;
            d["command_group_error"] = _cmdGroupError;
            d["command_group_activated"] = _cmdGroupActivated;
            d["command_ids"] = _commandIds;
            d["command_names"] = _commandNames;
            d["taskpane_created"] = _taskPaneCreated;
            d["taskpane_handle_attached"] = _taskPaneHandleAttached;
            d["taskpane_shown"] = _taskPaneShown;
            d["property_page_created"] = _propertyPageCreated;
            d["property_page_create_error"] = _propertyPageCreateError;
            d["property_page_show_code"] = _propertyPageShowCode;
            d["property_page_shown"] = _propertyPageShown;
            d["property_page_activations"] = _pmHandler != null ? _pmHandler.ActivationCount : 0;
            d["property_page_closes"] = _pmHandler != null ? _pmHandler.CloseCount : 0;
            d["property_page_is_open"] = _pmHandler != null && _pmHandler.IsOpen;
            d["last_error"] = _lastError;
            return d;
        }

        private void UpdateTaskPaneLabel()
        {
            if (_taskPaneControl == null)
            {
                return;
            }
            string summary = string.Format(
                "连接：{0}\n进程 PID：{1}\n版本：{2}\n命令数：{3}\n任务窗格：{4}\n属性页打开次数：{5}",
                _connected ? "已连接" : "未连接",
                Process.GetCurrentProcess().Id,
                _swRevision,
                _commandIds.Count,
                _taskPaneShown ? "已显示" : (_taskPaneCreated ? "已创建" : "未创建"),
                _pmHandler != null ? _pmHandler.ActivationCount : 0);
            _taskPaneControl.SetStatusText(summary);
        }

        private void WriteStatusSnapshot()
        {
            try
            {
                string path = System.Environment.GetEnvironmentVariable("NSA_SW_ADDIN_STATUS_PATH");
                if (string.IsNullOrEmpty(path))
                {
                    path = Path.Combine(Path.GetTempPath(), "nsa-sw-addin-status.json");
                }
                string dir = Path.GetDirectoryName(path);
                if (!string.IsNullOrEmpty(dir))
                {
                    Directory.CreateDirectory(dir);
                }
                File.WriteAllText(path, GetStatusJson(), new UTF8Encoding(false));
            }
            catch
            {
            }
        }
    }
}
