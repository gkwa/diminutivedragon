variable "staleness_threshold_minutes" {
  type        = number
  default     = 15
  description = "Minutes of silence before the alarm fires"
}

resource "aws_dynamodb_table" "telemetry" {
  name         = "temp1_telemetry"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "device_id"
  range_key    = "timestamp"

  attribute {
    name = "device_id"
    type = "S"
  }

  attribute {
    name = "timestamp"
    type = "N"
  }

  deletion_protection_enabled = false
  table_class                 = "STANDARD"
  tags = {
    Project = "diminutivedragon"
  }
}

resource "aws_iam_role" "iot_to_dynamodb" {
  name = "temp1_iot_to_dynamodb_role"

  tags = {
    Project = "diminutivedragon"
  }

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "iot.amazonaws.com"
        }
      }
    ]
  })
}

resource "aws_iam_role_policy" "iot_to_dynamodb_policy" {
  name = "temp1_iot_to_dynamodb_policy"
  role = aws_iam_role.iot_to_dynamodb.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = [
          "dynamodb:PutItem"
        ]
        Effect   = "Allow"
        Resource = aws_dynamodb_table.telemetry.arn
      }
    ]
  })
}

resource "aws_iot_topic_rule" "telemetry_to_dynamodb" {
  name        = "temp1_telemetry_to_dynamodb"
  description = "Routes TEMP-1 telemetry to DynamoDB"
  enabled     = true
  sql         = "SELECT * FROM 'dt/temp-1/+/telemetry'"
  sql_version = "2016-03-23"

  tags = {
    Project = "diminutivedragon"
  }

  dynamodbv2 {
    put_item {
      table_name = aws_dynamodb_table.telemetry.name
    }
    role_arn = aws_iam_role.iot_to_dynamodb.arn
  }
}

data "aws_ssm_parameter" "alert_email" {
  name = "/temp1/alert_email"
}

resource "aws_sns_topic" "alerts" {
  name = "temp1_alerts"

  tags = {
    Project = "diminutivedragon"
  }
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = data.aws_ssm_parameter.alert_email.value
}

resource "aws_cloudwatch_metric_alarm" "staleness" {
  alarm_name          = "temp1_telemetry_staleness"
  alarm_description   = "No telemetry writes for ${var.staleness_threshold_minutes} minutes"
  namespace           = "AWS/DynamoDB"
  metric_name         = "ConsumedWriteCapacityUnits"
  dimensions = {
    TableName = aws_dynamodb_table.telemetry.name
  }
  period              = var.staleness_threshold_minutes * 60
  statistic           = "Sum"
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  evaluation_periods  = 1
  datapoints_to_alarm = 1
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]

  tags = {
    Project = "diminutivedragon"
  }
}

output "dynamodb_table_name" {
  value = aws_dynamodb_table.telemetry.name
}

output "dynamodb_table_arn" {
  value = aws_dynamodb_table.telemetry.arn
}

output "iot_role_arn" {
  value = aws_iam_role.iot_to_dynamodb.arn
}
