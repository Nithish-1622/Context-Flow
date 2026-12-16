# Testing

The first validation gate is the frontend production build:

```powershell
cd frontend
npm run build
```

The backend validation gate is:

```powershell
cd backend
py manage.py check
py manage.py test
```

The next test phase should add API tests for owner isolation, message ordering, context token budgets, memory lifecycle, and study-document section updates, followed by browser tests for the end-to-end demonstration scenario in `Prompt.md`.
