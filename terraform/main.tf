terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }
}

provider "aws" {
  region = "us-west-2"
}

variable "alert_email" {
  type        = string
  description = "Email address to notify when telemetry goes stale"
}

variable "staleness_threshold_minutes" {
  type        = number
  default     = 15
  description = "Minutes of silence before the alarm fires"
}

module "iot_core" {
  source                      = "./modules/iot_core"
  alert_email                 = var.alert_email
  staleness_threshold_minutes = var.staleness_threshold_minutes
}

variable "device_ids" {
  type    = list(string)
  default = ["temp1_kitchen"]
}

module "devices" {
  source    = "./modules/iot_device"
  for_each  = toset(var.device_ids)
  device_id = each.key
}

output "device_certs" {
  value     = { for k, v in module.devices : k => v.certificate_pem }
  sensitive = true
}

output "device_private_keys" {
  value     = { for k, v in module.devices : k => v.private_key }
  sensitive = true
}
