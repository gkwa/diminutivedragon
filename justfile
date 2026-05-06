deploy:
	cd terraform && terraform init && terraform apply -auto-approve
	mkdir -p esphome/certs
	cd terraform && terraform output -raw device_certs | jq -r '.temp1_kitchen' > ../esphome/certs/device-cert.pem
	cd terraform && terraform output -raw device_private_keys | jq -r '.temp1_kitchen' > ../esphome/certs/device-key.pem
	# Note: AmazonRootCA1.pem must be downloaded manually or via curl
	curl -o esphome/certs/AmazonRootCA1.pem https://www.amazontrust.com/repository/AmazonRootCA1.pem

destroy:
	cd terraform && terraform destroy -auto-approve
	rm -rf esphome/certs

compile:
	esphome compile esphome/temp1.yaml
