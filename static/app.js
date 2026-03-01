// HomeVault AI — Frontend Logic

const photoInput = document.getElementById('photoInput');
const uploadZone = document.getElementById('uploadZone');
const previewWrap = document.getElementById('previewWrap');
const photoPreview = document.getElementById('photoPreview');
const scanBtn = document.getElementById('scanBtn');
const statusBar = document.getElementById('statusBar');
const statusText = document.getElementById('statusText');
const errorBar = document.getElementById('errorBar');
const errorText = document.getElementById('errorText');
const clearBtn = document.getElementById('clearBtn');
const manualToggle = document.getElementById('manualToggle');
const addressOverride = document.getElementById('addressOverride');

let selectedFile = null;
let manualMode = false;

// File selected
if (photoInput) {
  photoInput.addEventListener('change', (e) => {
    const file = e.target.files[0];
    if (!file) return;
    selectedFile = file;
    const reader = new FileReader();
    reader.onload = (ev) => {
      photoPreview.src = ev.target.result;
      uploadZone.style.display = 'none';
      previewWrap.style.display = 'block';
      scanBtn.disabled = false;
    };
    reader.readAsDataURL(file);
    hideError();
  });
}

// Clear photo
if (clearBtn) {
  clearBtn.addEventListener('click', () => {
    selectedFile = null;
    photoInput.value = '';
    previewWrap.style.display = 'none';
    uploadZone.style.display = 'block';
    if (!manualMode) scanBtn.disabled = true;
  });
}

// Manual address toggle
if (manualToggle) {
  manualToggle.addEventListener('click', () => {
    manualMode = !manualMode;
    addressOverride.style.display = manualMode ? 'block' : 'none';
    manualToggle.textContent = manualMode
      ? 'Upload a photo instead'
      : 'Enter address manually instead';
    scanBtn.disabled = !(selectedFile || manualMode);
  });
}

// Manual address input enables scan button
document.getElementById('manualAddress')?.addEventListener('input', function() {
  scanBtn.disabled = !this.value.trim();
});

// Scan button — submit photo or manual address
if (scanBtn) {
  scanBtn.addEventListener('click', async () => {
    const manualAddress = document.getElementById('manualAddress')?.value.trim();

    if (!selectedFile && !manualAddress) {
      showError('Please upload a photo or enter an address.');
      return;
    }

    showStatus('Processing photo…');
    scanBtn.disabled = true;

    try {
      const formData = new FormData();

      if (selectedFile) {
        formData.append('photo', selectedFile);
        if (manualAddress) formData.append('manual_address', manualAddress);
      } else {
        // Manual address only — create a placeholder file
        // We'll handle this server side via a special flag
        formData.append('manual_address', manualAddress);
        formData.append('manual_only', '1');
        // Create blank 1x1 placeholder
        const blob = new Blob([''], { type: 'image/jpeg' });
        formData.append('photo', blob, 'manual.jpg');
      }

      setStatus('Extracting address…');
      const res = await fetch('/scan', { method: 'POST', body: formData });
      const data = await res.json();

      if (!res.ok) {
        showError(data.error || 'Something went wrong.');
        scanBtn.disabled = false;
        return;
      }

      setStatus(`Found ${data.comps_count} comps! Loading…`);
      window.location.href = `/property/${data.property_id}`;

    } catch (err) {
      showError('Network error. Please try again.');
      scanBtn.disabled = false;
    }
  });
}

function showStatus(msg) {
  hideError();
  statusText.textContent = msg;
  statusBar.style.display = 'flex';
}
function setStatus(msg) { statusText.textContent = msg; }
function hideStatus() { statusBar.style.display = 'none'; }
function showError(msg) {
  hideStatus();
  errorText.textContent = msg;
  errorBar.style.display = 'block';
}
function hideError() { errorBar.style.display = 'none'; }
