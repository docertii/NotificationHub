const channel = document.querySelector('#id_channel');
const attachment = document.querySelector('#id_attachment');
function updateFields() {
  const telegram = channel.value === 'telegram';
  document.querySelector('#subject-field').hidden = telegram;
  document.querySelector('#id_subject').required = !telegram;
  document.querySelector('#recipient-label').textContent = telegram ? 'Chat ID или публичный канал' : 'Адрес электронной почты';
  document.querySelector('#id_recipient').placeholder = telegram ? '123456789 или @my_channel' : 'student@example.com';
  document.querySelector('#recipient-help').textContent = telegram ? 'Числовой chat_id личного чата или группы. Личный @username не подходит.' : 'Один адрес, например student@example.com.';
  const limit = telegram ? (attachment.files.length ? 1024 : 4096) : 10000;
  document.querySelector('#id_body').maxLength = limit;
  document.querySelector('#body-help').textContent = `Обычный текст, до ${limit} символов${telegram && attachment.files.length ? ' с вложением' : ''}.`;
}
channel.addEventListener('change', updateFields);
attachment.addEventListener('change', updateFields);
updateFields();
window.addEventListener('pageshow', () => {
  // The browser may restore the selected channel after the script first runs.
  requestAnimationFrame(() => requestAnimationFrame(updateFields));
  document.querySelector('#send-button').disabled = false;
  document.querySelector('#sending').textContent = '';
});
window.addEventListener('popstate', () => setTimeout(updateFields, 0));
document.querySelector('#notification-form').addEventListener('submit', () => {
  document.querySelector('#send-button').disabled = true;
  document.querySelector('#sending').textContent = ' Отправка… дождитесь ответа.';
});
