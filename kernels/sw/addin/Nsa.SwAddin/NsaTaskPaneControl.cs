using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace Nsa.SwAddin
{
    [ComVisible(true)]
    [Guid("3C8A9F12-1E4B-4D72-A65B-92E0D4F18A31")]
    [ProgId("Nsa.SwAddin.TaskPaneControl")]
    public sealed class NsaTaskPaneControl : UserControl
    {
        private readonly Label _titleLabel;
        private readonly Label _statusLabel;
        private readonly Button _openPageButton;
        private readonly Button _refreshButton;

        public event EventHandler OpenPropertyPageRequested;
        public event EventHandler RefreshRequested;

        public NsaTaskPaneControl()
        {
            BackColor = Color.FromArgb(245, 246, 248);
            Dock = DockStyle.Fill;
            Padding = new Padding(12);

            _titleLabel = new Label();
            _titleLabel.Text = "NSA SolidWorks 进程内插件";
            _titleLabel.Font = new Font("Microsoft YaHei UI", 10.5f, FontStyle.Bold);
            _titleLabel.AutoSize = true;
            _titleLabel.Location = new Point(12, 12);

            _statusLabel = new Label();
            _statusLabel.Text = "状态：等待初始化";
            _statusLabel.Font = new Font("Microsoft YaHei UI", 9.0f, FontStyle.Regular);
            _statusLabel.AutoSize = false;
            _statusLabel.Size = new Size(240, 120);
            _statusLabel.Location = new Point(12, 42);

            _openPageButton = new Button();
            _openPageButton.Text = "打开属性页";
            _openPageButton.Size = new Size(110, 30);
            _openPageButton.Location = new Point(12, 170);
            _openPageButton.Click += delegate
            {
                EventHandler handler = OpenPropertyPageRequested;
                if (handler != null)
                {
                    handler(this, EventArgs.Empty);
                }
            };

            _refreshButton = new Button();
            _refreshButton.Text = "刷新状态";
            _refreshButton.Size = new Size(110, 30);
            _refreshButton.Location = new Point(132, 170);
            _refreshButton.Click += delegate
            {
                EventHandler handler = RefreshRequested;
                if (handler != null)
                {
                    handler(this, EventArgs.Empty);
                }
            };

            Controls.Add(_titleLabel);
            Controls.Add(_statusLabel);
            Controls.Add(_openPageButton);
            Controls.Add(_refreshButton);
        }

        public void SetStatusText(string text)
        {
            if (IsDisposed)
            {
                return;
            }
            if (InvokeRequired)
            {
                try
                {
                    BeginInvoke(new Action<string>(SetStatusText), text);
                }
                catch
                {
                }
                return;
            }
            _statusLabel.Text = text ?? string.Empty;
        }
    }
}
