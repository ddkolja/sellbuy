PYTHON ?= python3

.PHONY: check check-syntax check-tests check-go

# Проверка перед выкладкой. Должна проходить на чистом клоне.
check: check-syntax check-tests check-go

check-syntax:
	$(PYTHON) -m compileall -q bots api/catalog
	@echo "синтаксис: ok"

check-tests:
	cd bots/sellbuy && BOT_TOKEN=test API_HASH=test GEMINI_API_KEY=test $(PYTHON) -m pytest -q
	cd bots/price && BOT_TOKEN=test GEMINI_API_KEY=test $(PYTHON) -m pytest -q

check-go:
	cd parser/shadow-go && go vet ./... && go test ./...
	cd api/catalog-go && go vet ./... && go test ./...
	@echo "go: ok"
