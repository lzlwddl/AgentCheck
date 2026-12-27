"""Fixed optional clipboard UI; report data never becomes executable script."""
import base64
import hashlib
from urllib.parse import quote


COPY_SCRIPT = """(() => {
  'use strict';
  for (const button of document.querySelectorAll('[data-copy-task]')) {
    const task = document.getElementById(button.dataset.copyTask);
    const status = document.getElementById(button.dataset.copyStatus);
    if (!task || !status) continue;
    button.addEventListener('click', async () => {
    try {
      if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error('unavailable');
      await navigator.clipboard.writeText(task.value);
      status.textContent = '已复制完整任务。请粘贴到你选择的 Agent；报告不会发送或执行。';
    } catch (_) {
      const panel = task.closest('details');
      if (panel) panel.open = true;
      task.focus();
      task.select();
      task.setSelectionRange(0, task.value.length);
      status.textContent = '自动复制不可用，已选中完整任务。请手动复制，或下载任务文本。';
    }
    });
  }
})();"""


def script_hash():
    """The CSP hash authorizes exactly this constant, with no dynamic code."""
    digest = hashlib.sha256(COPY_SCRIPT.encode('utf8')).digest()
    return 'sha256-' + base64.b64encode(digest).decode('ascii')


def task_download_uri(task):
    """A plaintext download remains available when only report.html is saved."""
    return 'data:text/plain;charset=utf-8,' + quote(task, safe='')
