variable "iot_log_level" {
  type        = string
  default     = "DEBUG"
  description = "IoT Core CloudWatch log verbosity; drop to WARN once the device is known healthy"
}

variable "iot_log_retention_days" {
  type        = number
  default     = 7
  description = "Days CloudWatch keeps IoT Core logs before expiring them"
}

resource "aws_cloudwatch_log_group" "iot" {
  name              = "AWSIotLogsV2"
  retention_in_days = var.iot_log_retention_days

  tags = {
    Project = "diminutivedragon"
  }
}

resource "aws_iam_role_policy" "iot_cloudwatch_logs" {
  name = "iot_cloudwatch_logs"
  role = aws_iam_role.iot_to_dynamodb.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
          "logs:DescribeLogGroups",
          "logs:DescribeLogStreams"
        ]
        Resource = "arn:aws:logs:*:*:log-group:${aws_cloudwatch_log_group.iot.name}:*"
      }
    ]
  })
}

resource "aws_iot_logging_options" "this" {
  default_log_level = var.iot_log_level
  role_arn          = aws_iam_role.iot_to_dynamodb.arn
}
