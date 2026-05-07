default:
	just --list

deploy:
	cd terraform && terraform init && terraform apply -auto-approve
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
		ghcr.io/esphome/esphome \
		--verbose compile temp1.yaml

upload:
	docker run --rm \
		-v "{{justfile_directory()}}/esphome:/config" \
		ghcr.io/esphome/esphome \
		upload temp1.yaml --device 192.168.1.113
