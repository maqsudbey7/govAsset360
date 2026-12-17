# Demo guide

Accounts: see utils/seed_demo.py; password is DEMO_PASSWORD.

| Scenario | Steps |
|---|---|
| 1. New computer | assets@: Add an asset, assign to an employee; director@: approve; open card, print QR; Scan QR |
| 2. Damaged printer | engineer@: report fault; assets@: accept and assign; engineer@: start; warehouse@: issue a part; engineer@: complete; director@: verify; open history |
| 3. Physical inventory | assets@: new check for a building; inventory@: scan, mark one missing and one in another room, submit; director@: approve |
| 4. Executive report | director@: Home, Reports and findings |
| 5. Department transfer | assets@: open an asset, Transfer; director@: Approvals |

Reset: admin@, Organization, "Reset demo data" (creates a fresh organization; nothing is deleted).
