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
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
    grafana = {
      source  = "grafana/grafana"
      version = "~> 3.0"
    }
  }
}

variable "grafana_token" {
  type      = string
  sensitive = true
}

provider "grafana" {
  url  = "https://taylormonacelli1.grafana.net"
  auth = var.grafana_token
}

provider "aws" {
  region = "us-west-2"
}

variable "staleness_threshold_minutes" {
  type        = number
  default     = 15
  description = "Minutes of silence before the alarm fires"
}

module "iot_core" {
  source                      = "./modules/iot_core"
  staleness_threshold_minutes = var.staleness_threshold_minutes
}

module "grafana_lambda" {
  source     = "./modules/grafana_lambda"
  table_name = module.iot_core.dynamodb_table_name
  table_arn  = module.iot_core.dynamodb_table_arn
}

output "grafana_proxy_url" {
  value       = module.grafana_lambda.function_url
  description = "Lambda function URL to use as the Grafana Infinity data source endpoint"
}

output "grafana_proxy_api_key" {
  value       = module.grafana_lambda.api_key
  sensitive   = true
  description = "API key to set as x-api-key header in the Grafana Infinity data source"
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
