DEV_YAML_PATH = compose/local/compose.local.yml
DEBUGPY_YAML_PATH = compose/local/compose.debugpy.yml

# Stack Naming
PROJECT_NAME = rideshare
STACK_NAME = rideshare
DEFAULT_TENANT_SCHEMA = rideshare

# Tests and scripts
PATH_TO_MANAGE = ./manage.py
TEST_DIR = tests
TEST_SETTINGS ?= config.settings.test
SCRIPTS_DIR = backend/core-common-django-apps/scripts

# Skills
SUBMODULE_SKILLS_DIR = backend/core-common-django-apps/.agents
PARENT_SKILLS_DIR = .agents

# Database Tools Configurations (Overrideable at runtime)
PG_TOOLS_GRANULAR_COMPOSE ?= compose/local/backend/postgres/pg_tools_granular.yml
PG_TOOLS_VOLUME_COMPOSE ?= compose/local/backend/postgres/pg_tools.yml
DOCKER_NETWORK ?= $(PROJECT_NAME)_default
POSTGRES_CONTAINER ?= $(or $(STACK_NAME),rideshare)_postgres
VOLUME_NAME ?= $(or $(STACK_NAME),rideshare)_local_pg_data
BACKUP_FILE ?=
PG_DUMP_DIR ?=
PG_BACKUP_DIR ?=
# DB_NAME ?=  # Optional: specify single database name (e.g. make db-dump DB_NAME=rideshare_db)

ADDITIONAL_COMPOSE_FILES ?= compose/local/compose.photon.yml compose/local/compose.flower.yml
ADDITIONAL_SERVICES ?= photon flower
ADDITIONAL_COMPOSE_ARGS = $(foreach file,$(ADDITIONAL_COMPOSE_FILES),-f $(file))

.PHONY: additional-services adons
additional-services:
	docker compose --env-file ./.env -p $(PROJECT_NAME) -f $(DEV_YAML_PATH) $(ADDITIONAL_COMPOSE_ARGS) up -d $(ADDITIONAL_SERVICES)

adons: additional-services

include backend/core-common-django-apps/scripts/common.mk
