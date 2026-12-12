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

## Deploy on Render
This repository includes a Render Blueprint at `render.yaml`. The app runs on Flask/Gunicorn.

## Initial trainer login
- Email: `trainer@pratikmanefitness.in`
- Password: `ChangeMe123!`

**Immediately change the trainer password and SECRET_KEY in Render environment variables before sharing the website.**

## Data storage notice
The default configuration uses SQLite. Render free web services have ephemeral filesystems, so SQLite data can be lost during redeploys, restarts or instance replacement. For durable multi-device storage, connect a dedicated PostgreSQL database and configure a PostgreSQL-backed data layer. Do not use another app's database for this project.

## Trainer
Pratik Mane · 8623836283
