variable "device_id" {
  description = "Unique ID for the TEMP-1 device"
  type        = string
}

resource "aws_iot_thing" "this" {
  name = var.device_id
}

resource "aws_iot_policy" "this" {
  name = "temp1_policy_${var.device_id}"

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
          "arn:aws:iot:*:*:topic/$aws/things/${var.device_id}/shadow/*"
        ]
      },
      {
        Action = ["iot:Subscribe"]
        Effect = "Allow"
        Resource = [
          "arn:aws:iot:*:*:topicfilter/dt/temp-1/${var.device_id}/command",
          "arn:aws:iot:*:*:topicfilter/${var.device_id}/*",
          "arn:aws:iot:*:*:topicfilter/$aws/things/${var.device_id}/shadow/*"
        ]
      },
      {
        Action = ["iot:Receive"]
        Effect = "Allow"
        Resource = [
          "arn:aws:iot:*:*:topic/dt/temp-1/${var.device_id}/command",
          "arn:aws:iot:*:*:topic/${var.device_id}/*",
          "arn:aws:iot:*:*:topic/$aws/things/${var.device_id}/shadow/*"
        ]
      }
    ]
  })
}

resource "aws_iot_certificate" "this" {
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
  value     = aws_iot_certificate.this.private_key
  sensitive = true
}
