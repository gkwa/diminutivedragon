variable "device_id" {
  description = "Unique ID for the TEMP-1 device"
  type        = string
}

resource "aws_iot_thing" "this" {
  name = var.device_id
}

resource "aws_iot_policy" "this" {
  name = "temp1_policy_${var.device_id}"

  tags = {
    Project = "diminutivedragon"
  }

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = ["iot:Connect"]
        Effect = "Allow"
        Resource = ["arn:aws:iot:*:*:client/${var.device_id}"]
      },
      {
        Action = ["iot:Publish", "iot:RetainPublish"]
        Effect = "Allow"
        Resource = [
          "arn:aws:iot:*:*:topic/dt/temp-1/${var.device_id}/telemetry",
          "arn:aws:iot:*:*:topic/${var.device_id}/*",
          "arn:aws:iot:*:*:topic/$aws/things/${var.device_id}/shadow/*",
          "arn:aws:iot:*:*:topic/esphome/discover/${var.device_id}"
        ]
      },
      {
        Action = ["iot:Subscribe"]
        Effect = "Allow"
        Resource = [
          "arn:aws:iot:*:*:topicfilter/dt/temp-1/${var.device_id}/command",
          "arn:aws:iot:*:*:topicfilter/${var.device_id}/*",
          "arn:aws:iot:*:*:topicfilter/$aws/things/${var.device_id}/shadow/*",
          "arn:aws:iot:*:*:topicfilter/esphome/ping/${var.device_id}",
          "arn:aws:iot:*:*:topicfilter/esphome/discover",
          "arn:aws:iot:*:*:topicfilter/esphome/#"
        ]
      },
      {
        Action = ["iot:Receive"]
        Effect = "Allow"
        Resource = [
          "arn:aws:iot:*:*:topic/dt/temp-1/${var.device_id}/command",
          "arn:aws:iot:*:*:topic/${var.device_id}/*",
          "arn:aws:iot:*:*:topic/$aws/things/${var.device_id}/shadow/*",
          "arn:aws:iot:*:*:topic/esphome/ping/${var.device_id}",
          "arn:aws:iot:*:*:topic/esphome/discover",
          "arn:aws:iot:*:*:topic/esphome/#"
        ]
      }
    ]
  })
}

resource "tls_private_key" "this" {
  algorithm   = "ECDSA"
  ecdsa_curve = "P256"
}

resource "tls_cert_request" "this" {
  private_key_pem = tls_private_key.this.private_key_pem

  subject {
    common_name = var.device_id
  }
}

resource "aws_iot_certificate" "this" {
  csr    = tls_cert_request.this.cert_request_pem
  active = true
}

resource "aws_iot_thing_principal_attachment" "this" {
  principal = aws_iot_certificate.this.arn
  thing     = aws_iot_thing.this.name
}

resource "aws_iot_policy_attachment" "this" {
  policy = aws_iot_policy.this.name
  target = aws_iot_certificate.this.arn
}

output "certificate_pem" {
  value     = aws_iot_certificate.this.certificate_pem
  sensitive = true
}

output "private_key" {
  value     = tls_private_key.this.private_key_pem_pkcs8
  sensitive = true
}
