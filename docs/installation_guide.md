# Installation Guide — Emotion-Based Selfie Analyzer

## Prerequisites
- **Operating System**: Windows 10/11 (PowerShell), macOS, or Linux
- **Python**: **3.10 – 3.12** (recommended for TensorFlow 2.16–2.18 compatibility). On Windows, check *"Add Python to PATH"* during installation.
- **MySQL**: **8.0+** server installed and running locally
- **Browser**: Modern Chrome, Edge, Firefox, or Safari (for webcam `getUserMedia` support on `localhost` or `https://`)
- **Dataset**: Original **FER-2013** dataset ZIP archive or extracted `train/` & `test/` folders

## Step-by-Step Setup (Windows PowerShell)

### 1. Open Project Folder
```powershell
cd "C:\Users\surendhar\Downloads\Emotion based selfie analyzer"
```

### 2. Create & Activate Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

*(If PowerShell blocks script execution, run once: `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`.)*

### 3. Install Python Dependencies
```powershell
pip install -r requirements.txt
```

### 4. Configure Environment Variables
```powershell
Copy-Item .env.example .env
```
Generate a strong random `SECRET_KEY`:
```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```
Open `.env` and fill in `SECRET_KEY`, `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, and `DB_NAME`. Never commit `.env`.

### 5. Verify Database & App Configuration
Proceed to [database_setup.md](database_setup.md), then [dataset_and_training.md](dataset_and_training.md).
