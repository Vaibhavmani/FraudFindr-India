# Contributing to FraudFindr India

First off, thank you for considering contributing to **FraudFindr India**! It's people like you who make this tool a better forensic resource for the community.

## 🔍 How Can You Contribute?

### 1. Adding New Bank Parsers
Currently, we support SBI and HDFC. If you have access to anonymized sample statements from other Indian banks (ICICI, Axis, PNB, etc.), you can contribute by:
- Adding a new parser logic in `backend/services/parser.py`.
- Updating the `AccountMeta` mappings.

### 2. Refining Forensic Rules
Our anomaly detection engine is built on standard PMLA and RBI guidelines. If you are a forensic professional and notice a missing pattern (e.g., specific UPI fraud signatures), please:
- Open an Issue to discuss the logic.
- Implement the rule in `backend/services/fraud_engine/rules.py` or `backend/services/anomaly_detector_v2.py`.

### 3. Improving UI/UX
The dashboard aims to be investigator-centric. Contributions to the React frontend (data visualization, graph interactions, or report layouts) are always welcome.

## 🚀 Getting Started

1.  **Fork** the repository.
2.  **Clone** your fork: `git clone https://github.com/Vaibhavmani/FraudFindr-India.git`
3.  **Create a branch** for your feature: `git checkout -b feature/amazing-feature`
4.  **Install dependencies**:
    - Backend: `pip install -r backend/requirements.txt`
    - Frontend: `npm install --prefix frontend`
5.  **Run locally**: Use `start.bat` on Windows.

## ⚖️ Legal & Ethical Note
This project is for **Forensic Research and Law Enforcement Use** only.
- **NEVER** upload real, non-anonymized bank statements to public issues or pull requests.
- Ensure all sample data used for testing is synthetic or properly redacted.

## 📝 License
By contributing, you agree that your contributions will be licensed under the **MIT License**.
