const form = document.querySelector('form');
const button = form.querySelector('button');
const statusLine = document.querySelector('#status');
const answer = document.querySelector('#answer');
let first = true;
const chatSession = crypto.randomUUID().replaceAll('-', '');
form.addEventListener('submit', async event => {
  event.preventDefault();
  const message = document.querySelector('#message').value.trim();
  if (!message) return;
  button.disabled = true;
  answer.textContent = '';
  answer.parentElement.hidden = true;
  statusLine.textContent = first ? 'Waking up the server, please wait' : 'Waiting for an answerâ€¦';
  try {
    const response = await fetch(chatURL, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Chat-Session': chatSession}, body: JSON.stringify({message})});
    if ([429, 503].includes(response.status)) {
      statusLine.textContent = 'The service is busy or a usage limit was reached. Please try again later.';
      return;
    }
    if (!response.ok) throw new Error('Request failed');
    first = false;
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      answer.parentElement.hidden = false;
      statusLine.textContent = '';
      answer.append(document.createTextNode(value));
    }
    statusLine.textContent = 'Answer complete.';
  } catch {
    statusLine.textContent = 'The request was interrupted. Please try again.';
  } finally {
    button.disabled = false;
  }
});
