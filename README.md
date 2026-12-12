# Pratik Mane Fitness

Gym and personal fitness management web application for trainer Pratik Mane.

## Features
- Trainer and member login
- Member profile management
- Weekly workout planner (2–7 days)
- Diet plan assignment
- Mifflin–St Jeor calorie and macro estimator
- Member weight progress logging
- Trainer WhatsApp contact

## Database: TiDB Cloud Starter (MySQL compatible)

The Flask backend uses TiDB through `mysql-connector-python`. On the first API request, it creates these tables if they do not already exist: `users`, `members`, `workouts`, `diets`, and `progress`.

Configure these environment variables on Render:

| Variable | Description |
|---|---|
| `DB_HOST` | TiDB public endpoint hostname |
| `DB_PORT` | TiDB port (normally `4000`) |
| `DB_USER` | TiDB generated username |
| `DB_PASSWORD` | TiDB generated password |
| `DB_NAME` | Database name, for example `gym_database` |
| `DB_SSL_CA` | Absolute path to the TiDB CA certificate file on Render |

TiDB Starter public endpoints require TLS. Upload the downloaded TiDB CA certificate to the Render service as a Secret File, then set `DB_SSL_CA` to the mounted file path (for example, `/etc/secrets/tidb-ca.pem`). Do not commit database passwords or private credentials to GitHub.

After configuring the variables and certificate, redeploy the service and test:

`https://YOUR-SERVICE.onrender.com/api/health`

A successful response reports `ok: true`, `database: "connected"`, and `engine: "TiDB MySQL"`.

## Deploy on Render

This repository includes a Render Blueprint at `render.yaml`. The app runs on Flask/Gunicorn. Configure the TiDB environment variables and CA Secret File in the Render dashboard before using the API.

## Initial trainer login

- Email: `trainer@pratikmanefitness.in`
- Password: `ChangeMe123!`

Immediately change the trainer password and `SECRET_KEY` in Render environment variables before sharing the website. Also set a new `TRAINER_PASSWORD` before the first successful database initialization.

## Trainer

Pratik Mane · 8623836283
