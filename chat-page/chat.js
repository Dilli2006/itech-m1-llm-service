const $ = selector => document.querySelector(selector);
const form = $('form');
const input = $('#message');
const answer = $('#answer');
const statusLine = $('#status');
const chatSession = crypto.randomUUID().replaceAll('-', '');
const docs = $('#docs');
docs.href = new URL('/docs', chatURL);
docs.hidden = false;

const modes = {
  chat: {
    title: 'Ask a question', description: 'Send a prompt and watch the answer arrive as it’s written.',
    label: 'Your question', placeholder: 'What would you like to know?', action: 'Send',
    examples: [['Embeddings', 'Explain embeddings with a simple example.'], ['Caching', 'How does caching speed up repeated questions?']]
  },
  extract: {
    title: 'Extract a payment', description: 'Turn a payment note into a name, amount, and date.',
    label: 'Payment note', placeholder: 'Paste a payment note here…', action: 'Extract',
    examples: [['One payment', 'Rahul paid 500 rupees on 3 Dec.'], ['Missing date', 'Mira paid 750 rupees for the course.']]
  }
};
let mode = 'chat';
let first = true;
const drafts = {chat: '', extract: ''};

function selectMode(next) {
  drafts[mode] = input.value;
  mode = next;
  const settings = modes[mode];
  for (const key of Object.keys(modes)) $('#' + key).setAttribute('aria-pressed', String(mode === key));
  $('h1').firstChild.textContent = settings.title;
  $('#description').textContent = settings.description;
  $('label').textContent = settings.label;
  input.placeholder = settings.placeholder;
  input.value = drafts[mode];
  $('#send').firstChild.textContent = settings.action + ' ';
  $('#examples').replaceChildren();
  for (const [label, text] of settings.examples) {
    const example = document.createElement('button');
    example.textContent = label;
    example.type = 'button';
    example.onclick = () => { input.value = text; input.focus(); };
    $('#examples').append(example);
  }
  $('#result').hidden = true;
  $('#result-title').textContent = mode === 'chat' ? 'Answer' : 'Payment details';
  answer.classList.toggle('json', mode === 'extract');
  statusLine.textContent = '';
}
for (const key of Object.keys(modes)) $('#' + key).onclick = () => { if (mode !== key) selectMode(key); };
selectMode('chat');
input.onkeydown = event => {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !$('#send').disabled) {
    event.preventDefault();
    form.requestSubmit();
  }
};
form.onsubmit = async event => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text || $('#send').disabled) return;
  const buttons = document.querySelectorAll('button');
  for (const button of buttons) button.disabled = true;
  const chat = mode === 'chat';
  answer.replaceChildren();
  $('#result').hidden = true;
  statusLine.textContent = first ? 'Waking up the server, please wait' : 'Waiting for a response…';
  try {
    const response = await fetch(new URL(chat ? '/chat' : '/extract', chatURL), {
      method: 'POST',
      headers: {'Content-Type': 'application/json', ...(chat ? {'X-Chat-Session': chatSession} : {})},
      body: JSON.stringify(chat ? {message: text} : {text})
    });
    if ([429, 503].includes(response.status)) {
      statusLine.textContent = 'The service is busy or a usage limit was reached. Please try again later.';
      return;
    }
    if (!response.ok) throw new Error('Request failed');
    first = false;
    if (chat) {
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      while (true) {
        const {done, value} = await reader.read();
        if (done) break;
        $('#result').hidden = false;
        statusLine.textContent = '';
        answer.append(document.createTextNode(value));
      }
    } else {
      answer.textContent = JSON.stringify(await response.json(), null, 2);
      $('#result').hidden = false;
    }
    statusLine.textContent = chat ? 'Answer complete.' : 'Extraction complete.';
  } catch {
    statusLine.textContent = 'The request was interrupted. Please try again.';
  } finally {
    for (const button of buttons) button.disabled = false;
  }
};
