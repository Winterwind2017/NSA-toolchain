using System;
using System.Runtime.InteropServices;
using SolidWorks.Interop.swpublished;

namespace Nsa.SwAddin
{
    [ComVisible(true)]
    [Guid("9E1B5C44-7F20-4A98-B3D1-5C6A8E0F42D7")]
    public sealed class NsaPropertyPageHandler : IPropertyManagerPage2Handler9
    {
        private readonly Action _onStateChanged;

        public int ActivationCount { get; private set; }
        public int CloseCount { get; private set; }
        public int LastCloseReason { get; private set; }
        public string LastTextValue { get; private set; }
        public bool IsOpen { get; private set; }

        public NsaPropertyPageHandler(Action onStateChanged)
        {
            _onStateChanged = onStateChanged;
            LastTextValue = string.Empty;
        }

        private void Notify()
        {
            if (_onStateChanged != null)
            {
                _onStateChanged();
            }
        }

        public void AfterActivation()
        {
            ActivationCount++;
            IsOpen = true;
            Notify();
        }

        public void OnClose(int Reason)
        {
            LastCloseReason = Reason;
        }

        public void AfterClose()
        {
            CloseCount++;
            IsOpen = false;
            Notify();
        }

        public bool OnHelp() { return false; }
        public bool OnPreviousPage() { return false; }
        public bool OnNextPage() { return false; }
        public bool OnPreview() { return true; }
        public void OnWhatsNew() { }
        public void OnUndo() { }
        public void OnRedo() { }
        public bool OnTabClicked(int Id) { return true; }
        public void OnGroupExpand(int Id, bool Expanded) { }
        public void OnGroupCheck(int Id, bool Checked) { }
        public void OnCheckboxCheck(int Id, bool Checked) { }
        public void OnOptionCheck(int Id) { }
        public void OnButtonPress(int Id) { }

        public void OnTextboxChanged(int Id, string Text)
        {
            LastTextValue = Text ?? string.Empty;
            Notify();
        }

        public void OnNumberboxChanged(int Id, double Value) { }
        public void OnComboboxEditChanged(int Id, string Text) { }
        public void OnComboboxSelectionChanged(int Id, int Item) { }
        public void OnListboxSelectionChanged(int Id, int Item) { }
        public void OnSelectionboxFocusChanged(int Id) { }
        public void OnSelectionboxListChanged(int Id, int Count) { }
        public void OnSelectionboxCalloutCreated(int Id) { }
        public void OnSelectionboxCalloutDestroyed(int Id) { }

        public bool OnSubmitSelection(int Id, object Selection, int SelType, ref string ItemText)
        {
            return true;
        }

        public int OnActiveXControlCreated(int Id, bool Status) { return 0; }
        public void OnSliderPositionChanged(int Id, double Value) { }
        public void OnSliderTrackingCompleted(int Id, double Value) { }
        public bool OnKeystroke(int Wparam, int Message, int Lparam, int Id) { return false; }
        public void OnPopupMenuItem(int Id) { }
        public void OnPopupMenuItemUpdate(int Id, ref int retval) { retval = 1; }
        public void OnGainedFocus(int Id) { }
        public void OnLostFocus(int Id) { }
        public int OnWindowFromHandleControlCreated(int Id, bool Status) { return 0; }
        public void OnListboxRMBUp(int Id, int PosX, int PosY) { }
        public void OnNumberBoxTrackingCompleted(int Id, double Value) { }
    }
}
