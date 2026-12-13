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
  reader: {
    title: 'Ask the document', description: 'Explore the NIST AI Risk Management Framework. Each supported answer links to a page in the reading packet.',
    label: 'Document question', placeholder: 'Ask about a risk, a policy, or a framework attribute…', action: 'Ask',
    examples: [['Core functions', 'Name the four functions of the AI RMF Core.'], ['Table lookup', 'What does GOVERN 1.1 require?'], ['Scan lookup', 'What does Appendix D call a living document?']]
  },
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
const drafts = {reader: '', chat: '', extract: ''};
const history = [];

function selectMode(next) {
  drafts[mode] = input.value;
  mode = next;
  const settings = modes[mode];
  for (const key of Object.keys(modes)) $('#' + key).setAttribute('aria-pressed', String(mode === key));
  $('h1').firstChild.textContent = settings.title;
  $('#description').textContent = settings.description;
  $('label').textContent = settings.label;
  input.placeholder = settings.placeholder;
  input.maxLength = mode === 'reader' ? 1200 : 8000;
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
  $('#result-title').textContent = mode === 'extract' ? 'Payment details' : 'Answer';
  answer.classList.toggle('json', mode === 'extract');
  statusLine.textContent = '';
}
for (const key of Object.keys(modes)) $('#' + key).onclick = () => { if (mode !== key) selectMode(key); };
selectMode('reader');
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
    const readerMode = mode === 'reader';
    const response = await fetch(new URL(readerMode ? '/answer' : chat ? '/chat' : '/extract', chatURL), {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-Chat-Session': chatSession},
      body: JSON.stringify(readerMode ? {question: text, history: history.slice(-6)} : chat ? {message: text} : {text})
    });
    if ([429, 503].includes(response.status)) {
      statusLine.textContent = 'The service is busy or a usage limit was reached. Please try again later.';
      return;
    }
    if (response.status === 422) {
      const error = await response.json();
      statusLine.textContent = typeof error.detail === 'string' ? error.detail : 'Check the input and try again.';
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
    } else if (readerMode) {
      const result = await response.json();
      answer.textContent = result.answer;
      for (const cite of result.citations) {
        const block = document.createElement('blockquote');
        const link = document.createElement('a');
        link.href = 'https://raw.githubusercontent.com/Dilli2006/itech-m1-llm-service/main/corpus/AI-RMF-Reader.pdf#page=' + Number(cite.page);
        link.textContent = 'Reading packet · page ' + cite.page;
        block.append(link, document.createTextNode('\n' + cite.quote));
        answer.append(block);
      }
      history.push({role:'user',content:text},{role:'assistant',content:result.answer.slice(0,1200)});
      if (history.length > 6) history.splice(0, history.length - 6);
      $('#result').hidden = false;
    } else {
      answer.textContent = JSON.stringify(await response.json(), null, 2);
      $('#result').hidden = false;
    }
    statusLine.textContent = mode === 'extract' ? 'Extraction complete.' : 'Answer complete.';
  } catch {
    statusLine.textContent = 'The request was interrupted. Please try again.';
  } finally {
    for (const button of buttons) button.disabled = false;
  }
};
