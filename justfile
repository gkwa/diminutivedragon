default:
	just --list

deploy:
	cd terraform && terraform init && terraform apply -auto-approve -var-file=grafana.tfvars
	mkdir -p esphome/certs
	cd terraform && terraform output -json device_certs | jq -r '.temp1_kitchen' > ../esphome/certs/device-cert.pem
	cd terraform && terraform output -json device_private_keys | jq -r '.temp1_kitchen' > ../esphome/certs/device-key.pem
	curl -o esphome/certs/AmazonRootCA1.pem https://www.amazontrust.com/repository/AmazonRootCA1.pem

destroy:
	cd terraform && terraform destroy -auto-approve
	rm -rf esphome/certs

compile:
	docker run --rm \
		-v "{{justfile_directory()}}/esphome:/config" \
		-v "$HOME/.platformio:/root/.platformio" \
		ghcr.io/esphome/esphome \
		--verbose compile temp1.yaml

# device defaults to mDNS hostname after first flash; override with: just upload device=<ip>
# On first flash (before our firmware runs), use: just upload device=apollo-temp-1-r2-2ba3fc.local
# If upload fails, the device IP may have changed — check router DHCP leases.
device := "temp1-kitchen.local"

upload:
	docker run --rm \
		-v "{{justfile_directory()}}/esphome:/config" \
		-v "$HOME/.platformio:/root/.platformio" \
		ghcr.io/esphome/esphome \
		upload temp1.yaml --device {{device}}

logs:
	docker run --rm \
		-v "{{justfile_directory()}}/esphome:/config" \
		ghcr.io/esphome/esphome \
		logs temp1.yaml --device {{device}}

grafana-export:
	@uv run --quiet --no-active --script "{{justfile_directory()}}/grafana/export.py"

grafana-rebuild:
	@uv run --quiet --no-active --script "{{justfile_directory()}}/grafana/rebuild.py"

grafana-destroy:
	@uv run --quiet --no-active --script "{{justfile_directory()}}/grafana/rebuild.py" --destroy-only

grafana-check:
	@uv run --quiet --no-active --script "{{justfile_directory()}}/grafana/check.py"
