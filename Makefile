.PHONY: help setup migrate seed run test lint docker-up docker-down celery

help:
	@echo "BlackDeeds Platform - Available Commands"
	@echo "=========================================="
	@echo "setup          - Install dependencies"
	@echo "migrate        - Run database migrations"
	@echo "makemigrations - Create new migrations"
	@echo "seed           - Seed initial data"
	@echo "run            - Start development server"
	@echo "test           - Run test suite"
	@echo "lint           - Run code linter"
	@echo "shell          - Django shell"
	@echo "celery         - Start Celery worker"
	@echo "celery-beat    - Start Celery beat"
	@echo "docker-up      - Start all services with Docker"
	@echo "docker-down    - Stop Docker services"
	@echo "static         - Collect static files"
	@echo "superuser      - Create superuser"

setup:
	pip install -r requirements.txt

makemigrations:
	python manage.py makemigrations accounts
	python manage.py makemigrations certificates
	python manage.py makemigrations blockchain
	python manage.py makemigrations audit
	python manage.py makemigrations zkp
	python manage.py makemigrations ipfs_storage
	python manage.py makemigrations compliance
	python manage.py makemigrations fraud_detection
	python manage.py makemigrations notary
	python manage.py makemigrations bank
	python manage.py makemigrations property_dev
	python manage.py makemigrations land_owner

migrate:
	python manage.py migrate

seed:
	python manage.py seed_initial_data \
		--admin-email admin@blackdeeds.id \
		--admin-password "BlackDeeds@Admin2024!"

run:
	python manage.py runserver 0.0.0.0:8000

test:
	python manage.py test apps/ --verbosity=2 --parallel

lint:
	flake8 apps/ config/ --max-line-length=120 --exclude=migrations

shell:
	python manage.py shell_plus

celery:
	celery -A config worker -l info --concurrency=4

celery-beat:
	celery -A config beat -l info

docker-up:
	docker-compose up -d

docker-down:
	docker-compose down

static:
	python manage.py collectstatic --noinput

superuser:
	python manage.py createsuperuser

logs:
	tail -f logs/blackdeeds.log

check:
	python manage.py check --deploy

api-docs:
	@echo "API docs available at: http://localhost:8000/api/docs/"
	@echo "ReDoc available at:    http://localhost:8000/api/redoc/"
	@echo "OpenAPI schema:        http://localhost:8000/api/schema/"
