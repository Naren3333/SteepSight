# SteepSight

SteepSight is a full-stack exploratory data analysis workspace that lets people upload a dataset, inspect its headers, compare columns, build interactive plots, and run linear regression from a warm, deliberate UI.

## Stack

- Frontend: React + Vite + Plotly
- Backend API: ASP.NET Core (.NET 8)
- Analytics engine: Python + FastAPI + pandas + scipy

## What it does

- Upload CSV, XLS, or XLSX files
- Profile headers and infer useful column roles
- Preview rows and column quality
- Build scatter, line, bar, histogram, and box plots
- Apply filters before analysis
- Run linear regression with slope, intercept, p-value, and R-squared

## Local run

1. Start the analytics service
   - `cd analytics`
   - `python -m venv .venv`
   - `.venv\Scripts\activate`
   - `pip install -r requirements.txt`
   - `uvicorn steepsight_analytics.main:app --reload --port 8011`
2. Start the API
   - `cd api`
   - `dotnet restore`
   - `dotnet run`
3. Start the frontend
   - `cd frontend`
   - `npm install`
   - `npm run dev`

The frontend expects the API on `http://localhost:5188`, and the API expects the analytics service on `http://localhost:8011`.
