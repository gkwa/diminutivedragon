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
    Project = "TEMP-1"
  }
}

resource "aws_iam_role" "iot_to_dynamodb" {
  name = "temp1_iot_to_dynamodb_role"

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

  dynamodbv2 {
    put_item {
      table_name = aws_dynamodb_table.telemetry.name
    }
    role_arn = aws_iam_role.iot_to_dynamodb.arn
  }
}

output "dynamodb_table_name" {
  value = aws_dynamodb_table.telemetry.name
}

output "iot_role_arn" {
  value = aws_iam_role.iot_to_dynamodb.arn
}
