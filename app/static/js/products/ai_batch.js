const PRODUCT_IDS = window.aiBatchConfig?.productIds || [];
const PRODUCT_DETAIL_BASE_URL = window.aiBatchConfig?.productDetailBaseUrl || '/products/';
const TOTAL_PRODUCTS = PRODUCT_IDS.length;

let queue = [...PRODUCT_IDS];
let isRunning = false;
let isPaused = false;
let isStopped = false;
let processedCount = 0;
let successCount = 0;
let noMatchCount = 0;
let errorCount = 0;

const allResults = [];
const resultByProductId = new Map();
let selectedPromptId = null;
let sortKey = 'source';
let sortDirection = 'asc';
const CSRF_TOKEN = document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || '';

document.getElementById('concurrency').addEventListener('input', function () {
  document.getElementById('concurrency-val').textContent = this.value;
});

document.getElementById('prompt-selector').addEventListener('change', function () {
  const selectedOption = this.options[this.selectedIndex];
  if (this.value) {
    selectedPromptId = parseInt(this.value, 10);
    document.getElementById('custom-prompt').value = selectedOption.dataset.body || '';
    document.getElementById('prompt-desc-hint').textContent = selectedOption.dataset.description || '';
    document.getElementById('prompt-preview-details').open = true;
  } else {
    selectedPromptId = null;
    document.getElementById('custom-prompt').value = '';
    document.getElementById('prompt-desc-hint').textContent = '';
  }
});

function selectAllCompetitors(shouldSelect) {
  document.querySelectorAll('.competitor-check').forEach((checkbox) => {
    checkbox.checked = shouldSelect;
  });
}

function getSelectedCompetitors() {
  const checkedCompetitors = [...document.querySelectorAll('.competitor-check:checked')].map((checkbox) => checkbox.value);
  return checkedCompetitors.length > 0 ? checkedCompetitors : null;
}

document.getElementById('check-all-results').addEventListener('change', function () {
  document.querySelectorAll('.result-check').forEach((checkbox) => {
    checkbox.checked = this.checked;
  });
  updateResultControls();
});

document.getElementById('btn-start').addEventListener('click', startProcessing);
document.getElementById('btn-pause').addEventListener('click', function () {
  isPaused = !isPaused;
  this.innerHTML = isPaused
    ? '<i class="fas fa-play me-1"></i> Resume'
    : '<i class="fas fa-pause me-1"></i> Pause';
});
document.getElementById('btn-stop').addEventListener('click', function () {
  isStopped = true;
  isRunning = false;
  setProgress('Stopped.', 'secondary');
  document.getElementById('btn-start').disabled = false;
  document.getElementById('btn-pause').disabled = true;
  this.disabled = true;
});
document.getElementById('btn-confirm-all').addEventListener('click', confirmAll);
document.getElementById('btn-accept-all').addEventListener('click', acceptAllRows);
document.getElementById('btn-reject-all').addEventListener('click', rejectAllRows);
document.querySelectorAll('#results-table .sort-col').forEach((header) => {
  header.addEventListener('click', () => applySort(header.dataset.sort));
});

async function startProcessing() {
  if (isRunning) return;

  isRunning = true;
  isPaused = false;
  isStopped = false;
  processedCount = 0;
  successCount = 0;
  noMatchCount = 0;
  errorCount = 0;
  queue = [...PRODUCT_IDS];
  allResults.length = 0;
  resultByProductId.clear();

  document.getElementById('results-body').innerHTML = '';
  document.getElementById('btn-start').disabled = true;
  document.getElementById('btn-pause').disabled = false;
  document.getElementById('btn-stop').disabled = false;
  document.getElementById('btn-confirm-all').disabled = true;
  document.getElementById('btn-accept-all').disabled = true;
  document.getElementById('btn-reject-all').disabled = true;

  updateBadges();
  setProgress('Processing...', 'primary');

  const concurrency = parseInt(document.getElementById('concurrency').value, 10);
  const delayInMs = parseInt(document.getElementById('delay-ms').value, 10) || 0;
  const customPrompt = document.getElementById('custom-prompt').value.trim();
  const targetCompetitors = getSelectedCompetitors();

  const workers = Array.from({ length: concurrency }, () =>
    worker(delayInMs, customPrompt, targetCompetitors, selectedPromptId)
  );
  await Promise.all(workers);

  isRunning = false;
  document.getElementById('btn-start').disabled = false;
  document.getElementById('btn-pause').disabled = true;
  document.getElementById('btn-stop').disabled = true;
  document.getElementById('btn-confirm-all').disabled = successCount === 0;
  setProgress(
    `Completed: ${successCount} matches, ${noMatchCount} no match, ${errorCount} errors.`,
    successCount > 0 ? 'success' : 'secondary'
  );
}

async function worker(delayInMs, customPrompt, targetCompetitors, promptId) {
  while (true) {
    if (isStopped) break;
    while (isPaused) await sleep(300);
    if (isStopped) break;

    const productId = queue.shift();
    if (productId === undefined) break;

    document.getElementById(`qstatus-${productId}`).textContent = '...';

    try {
      const response = await fetch('/products/ai-batch/run', {
        method: 'POST',
        headers: jsonHeaders(),
        body: JSON.stringify({
          product_id: productId,
          prompt_id: promptId || null,
          prompt: !promptId && customPrompt ? customPrompt : null,
          target_competitors: targetCompetitors,
        }),
      });
      addResult(await response.json());
    } catch (error) {
      addResult({
        product_id: productId,
        error: error.message,
        matched_ids: [],
        matched_details: [],
        confidence: 0,
      });
    }

    processedCount += 1;
    updateProgress();
    if (delayInMs > 0) await sleep(delayInMs);
  }
}

function addResult(data) {
  const productId = data.product_id;
  const hasMatch = data.matched_ids && data.matched_ids.length > 0;
  const hasError = Boolean(data.error);

  if (hasError) {
    errorCount += 1;
    document.getElementById(`qstatus-${productId}`).textContent = 'ERR';
  } else if (hasMatch) {
    successCount += 1;
    document.getElementById(`qstatus-${productId}`).textContent = 'OK';
  } else {
    noMatchCount += 1;
    document.getElementById(`qstatus-${productId}`).textContent = 'NONE';
  }

  const matches = data.matched_ids || [];
  const decision = matches.length > 0 ? 'accepted' : 'pending';
  const rowData = {
    product_id: productId,
    title: data.title || '',
    matched_ids: matches,
    matched_details: data.matched_details || [],
    confidence: data.confidence || 0,
    error: data.error || null,
    decision,
  };

  allResults.push(rowData);
  resultByProductId.set(productId, rowData);
  updateBadges();

  const confidencePercent = data.confidence ? Math.round(data.confidence * 100) : 0;
  const confidenceColor = confidencePercent >= 80 ? 'success' : confidencePercent >= 50 ? 'warning' : 'secondary';
  const rowClass = hasError ? 'result-row-err' : hasMatch ? 'result-row-ok' : 'result-row-none';

  let matchedHtml = '';
  if (hasError) {
    matchedHtml = `<span class="text-danger small">${escapeHtml(data.error)}</span>`;
  } else if (hasMatch && data.matched_details && data.matched_details.length) {
    matchedHtml = data.matched_details
      .map((match) => `
      <div class="matched-product">
        <span class="badge rounded-pill me-1" style="background:rgba(47,128,237,0.12);color:#1d4ed8;font-size:0.75rem;">${escapeHtml(match.display_name)}</span>
        <code class="small">#${match.id} ${escapeHtml(match.sku)}</code>
        <small class="d-block text-muted">${escapeHtml(match.title.substring(0, 60))}${match.title.length > 60 ? '...' : ''}</small>
        ${match.pret ? `<strong class="small">${parseFloat(match.pret).toFixed(2)} lei</strong>` : ''}
      </div>`)
      .join('');
  } else if (hasMatch) {
    matchedHtml = data.matched_ids.map((matchedId) => `<span class="badge bg-success me-1">#${matchedId}</span>`).join('');
  } else {
    matchedHtml = '<span class="text-muted small">No match</span>';
  }

  if (data.reason) {
    matchedHtml += `<small class="d-block text-muted mt-1">${escapeHtml(data.reason)}</small>`;
  }

  const row = document.createElement('tr');
  row.id = `result-row-${productId}`;
  row.className = rowClass;
  row.dataset.id = String(productId);
  row.dataset.confidence = String(confidencePercent);
  row.dataset.matches = String((data.matched_ids || []).length);
  row.dataset.decision = decision;
  row.innerHTML = `
    <td>${hasMatch ? `<input type="checkbox" class="form-check-input result-check" data-id="${productId}" checked>` : ''}</td>
    <td>
      <a href="${getProductDetailUrl(productId)}" class="small fw-semibold" target="_blank" rel="noopener noreferrer">#${productId}</a>
      <code class="small d-block">${escapeHtml(data.sku || '-')}</code>
      <small class="d-block text-muted">${escapeHtml(data.title || '')}</small>
    </td>
    <td>${matchedHtml}</td>
    <td>${hasMatch ? `<span class="badge bg-${confidenceColor}">${confidencePercent}%</span>` : '—'}</td>
    <td>
      ${
        hasMatch
          ? `
        <div class="btn-group btn-group-sm" role="group">
          <button type="button" class="btn btn-outline-success row-accept" data-id="${productId}">Accept</button>
          <button type="button" class="btn btn-outline-danger row-reject" data-id="${productId}">Reject</button>
        </div>
      `
          : '<span class="text-muted small">—</span>'
      }
    </td>
    <td id="save-status-${productId}"><span class="text-muted small">—</span></td>
  `;

  document.getElementById('results-body').appendChild(row);
  bindRowDecisionButtons(row);
  updateRowDecisionUi(productId, decision);
  updateResultControls();
  renderSortedRows();
  row.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

async function confirmAll() {
  const checkedIds = [...document.querySelectorAll('.result-check:checked')].map((checkbox) => parseInt(checkbox.dataset.id, 10));
  if (!checkedIds.length) {
    alert('No selected results.');
    return;
  }

  const toSave = allResults.filter(
    (result) => checkedIds.includes(result.product_id) && result.matched_ids.length > 0 && result.decision === 'accepted'
  );
  if (!toSave.length) return;

  const confirmButton = document.getElementById('btn-confirm-all');
  confirmButton.disabled = true;
  confirmButton.innerHTML = '<i class="fas fa-spinner fa-spin me-1"></i> Saving...';

  const response = await fetch('/products/ai-batch/confirm', {
    method: 'POST',
    headers: jsonHeaders(),
    body: JSON.stringify({ results: toSave }),
  });
  const payload = await response.json();

  if (payload.ok) {
    toSave.forEach((result) => {
      const statusCell = document.getElementById(`save-status-${result.product_id}`);
      if (statusCell) {
        statusCell.innerHTML = '<span class="text-success"><i class="fas fa-check-circle"></i> Saved</span>';
      }
    });
    confirmButton.innerHTML = `<i class="fas fa-check me-1"></i> ${payload.saved} saved`;
  }
}

function bindRowDecisionButtons(row) {
  row.querySelector('.row-accept')?.addEventListener('click', async function () {
    await saveRowDecision(parseInt(this.dataset.id, 10), 'accepted');
  });
  row.querySelector('.row-reject')?.addEventListener('click', async function () {
    await saveRowDecision(parseInt(this.dataset.id, 10), 'rejected');
  });
  row.querySelector('.result-check')?.addEventListener('change', updateResultControls);
}

function setRowDecision(productId, decision) {
  const result = resultByProductId.get(productId);
  if (!result) return;

  result.decision = decision;
  const row = document.getElementById(`result-row-${productId}`);
  if (row) {
    row.dataset.decision = decision;
    const checkbox = row.querySelector('.result-check');
    if (checkbox) checkbox.checked = decision === 'accepted';
    updateRowDecisionUi(productId, decision);
  }
  updateResultControls();
}

async function saveRowDecision(productId, decision) {
  const result = resultByProductId.get(productId);
  if (!result) return;

  setRowDecision(productId, decision);

  const row = document.getElementById(`result-row-${productId}`);
  const statusCell = document.getElementById(`save-status-${productId}`);
  const decisionButtons = row ? [...row.querySelectorAll('.row-accept, .row-reject')] : [];
  decisionButtons.forEach((button) => {
    button.disabled = true;
  });
  if (statusCell) {
    statusCell.innerHTML = '<span class="text-muted small"><i class="fas fa-spinner fa-spin"></i> Saving...</span>';
  }

  try {
    const response = await fetch('/products/ai-batch/decision', {
      method: 'POST',
      headers: jsonHeaders(),
      body: JSON.stringify({
        product_id: productId,
        matched_ids: result.matched_ids || [],
        decision,
      }),
    });
    const payload = await response.json();
    if (!response.ok || !payload.ok) {
      throw new Error(payload.error || `HTTP ${response.status}`);
    }
    if (statusCell) {
      statusCell.innerHTML =
        decision === 'accepted'
          ? '<span class="text-success"><i class="fas fa-check-circle"></i> Accepted</span>'
          : '<span class="text-danger"><i class="fas fa-ban"></i> Rejected</span>';
    }
  } catch (error) {
    if (statusCell) {
      statusCell.innerHTML = `<span class="text-danger small">Error: ${escapeHtml(error.message || 'save failed')}</span>`;
    }
  } finally {
    decisionButtons.forEach((button) => {
      button.disabled = false;
    });
  }
}

function updateRowDecisionUi(productId, decision) {
  const row = document.getElementById(`result-row-${productId}`);
  if (!row) return;

  const acceptButton = row.querySelector('.row-accept');
  const rejectButton = row.querySelector('.row-reject');

  if (acceptButton) {
    acceptButton.classList.toggle('btn-success', decision === 'accepted');
    acceptButton.classList.toggle('btn-outline-success', decision !== 'accepted');
  }
  if (rejectButton) {
    rejectButton.classList.toggle('btn-danger', decision === 'rejected');
    rejectButton.classList.toggle('btn-outline-danger', decision !== 'rejected');
  }
}

async function acceptAllRows() {
  for (const result of allResults) {
    if (result.matched_ids.length > 0) {
      await saveRowDecision(result.product_id, 'accepted');
    }
  }
}

async function rejectAllRows() {
  for (const result of allResults) {
    if (result.matched_ids.length > 0) {
      await saveRowDecision(result.product_id, 'rejected');
    }
  }
}

function updateResultControls() {
  const hasMatches = allResults.some((result) => (result.matched_ids || []).length > 0);
  const selectedAcceptedCount = allResults.filter(
    (result) => result.decision === 'accepted' && result.matched_ids.length > 0
  ).length;

  document.getElementById('btn-accept-all').disabled = !hasMatches || isRunning;
  document.getElementById('btn-reject-all').disabled = !hasMatches || isRunning;
  document.getElementById('btn-confirm-all').disabled = selectedAcceptedCount === 0 || isRunning;
}

function applySort(key) {
  if (sortKey === key) {
    sortDirection = sortDirection === 'asc' ? 'desc' : 'asc';
  } else {
    sortKey = key;
    sortDirection = 'asc';
  }
  renderSortedRows();
}

function renderSortedRows() {
  const resultsBody = document.getElementById('results-body');
  const rows = [...resultsBody.querySelectorAll('tr[id^="result-row-"]')];
  const directionMultiplier = sortDirection === 'asc' ? 1 : -1;

  rows.sort((rowA, rowB) => {
    const valueA = getSortValue(rowA, sortKey);
    const valueB = getSortValue(rowB, sortKey);
    if (valueA < valueB) return -1 * directionMultiplier;
    if (valueA > valueB) return 1 * directionMultiplier;
    return 0;
  });

  rows.forEach((row) => resultsBody.appendChild(row));
}

function getSortValue(row, key) {
  if (key === 'source') return parseInt(row.dataset.id || '0', 10);
  if (key === 'matches') return parseInt(row.dataset.matches || '0', 10);
  if (key === 'confidence') return parseInt(row.dataset.confidence || '0', 10);
  if (key === 'decision') {
    const decision = row.dataset.decision || 'pending';
    if (decision === 'accepted') return 2;
    if (decision === 'rejected') return 1;
    return 0;
  }
  return 0;
}

function updateProgress() {
  const percentage = TOTAL_PRODUCTS > 0 ? Math.round((processedCount / TOTAL_PRODUCTS) * 100) : 0;
  document.getElementById('progress-bar').style.width = `${percentage}%`;
  document.getElementById('progress-stats').textContent = `${processedCount}/${TOTAL_PRODUCTS}`;
}

function setProgress(text, color) {
  document.getElementById('progress-text').textContent = text;
  document.getElementById('progress-bar').className = `progress-bar bg-${color}`;
}

function updateBadges() {
  document.getElementById('badge-ok').textContent = `${successCount} OK`;
  document.getElementById('badge-none').textContent = `${noMatchCount} -`;
  document.getElementById('badge-err').textContent = `${errorCount} ERR`;
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function escapeHtml(text) {
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function getProductDetailUrl(productId) {
  const baseUrl = PRODUCT_DETAIL_BASE_URL.endsWith('/')
    ? PRODUCT_DETAIL_BASE_URL
    : `${PRODUCT_DETAIL_BASE_URL}/`;
  return `${baseUrl}${encodeURIComponent(productId)}`;
}

function jsonHeaders() {
  const headers = { 'Content-Type': 'application/json' };
  if (CSRF_TOKEN) headers['X-CSRFToken'] = CSRF_TOKEN;
  return headers;
}

window.selectAllCompetitors = selectAllCompetitors;




