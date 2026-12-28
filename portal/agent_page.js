// A user gesture can write one pre-rendered string to the local clipboard.
// The request remains selectable if the browser blocks clipboard access.
for (const button of document.querySelectorAll('button[data-copy]')) {
  const field = document.getElementById(button.dataset.copy);
  const status = button.closest('.copy-area').querySelector('[role=status]');
  const prompt = field instanceof HTMLTextAreaElement;
  button.hidden = false;
  button.addEventListener('click', async () => {
    status.textContent = '';
    try {
      await navigator.clipboard.writeText(prompt ? field.value : field.textContent);
      status.textContent = prompt ? 'Copied. Paste the prompt into your agent.' : 'Command copied.';
    } catch {
      if (prompt) {
        field.closest('details').open = true;
        field.focus();
        field.select();
      } else {
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(field);
        selection.removeAllRanges();
        selection.addRange(range);
      }
      status.textContent = 'Automatic copy is unavailable. Use Copy on the selected text.';
    }
  });
}
