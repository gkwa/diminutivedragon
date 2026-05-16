variable "table_name" {
  type        = string
  description = "DynamoDB table name to read from"
}

variable "table_arn" {
  type        = string
  description = "DynamoDB table ARN for IAM policy"
}

data "archive_file" "lambda_zip" {
  type        = "zip"
  source_file = "${path.module}/../../../lambda/grafana_proxy.py"
  output_path = "${path.module}/grafana_proxy.zip"
}

resource "aws_iam_role" "lambda" {
  name = "temp1_grafana_proxy_role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "lambda_policy" {
  name = "temp1_grafana_proxy_policy"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action   = ["dynamodb:Query"]
        Effect   = "Allow"
        Resource = var.table_arn
      },
      {
        Action   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
        Effect   = "Allow"
        Resource = "arn:aws:logs:*:*:*"
      }
    ]
  })
}

resource "aws_lambda_function" "grafana_proxy" {
  filename         = data.archive_file.lambda_zip.output_path
  function_name    = "temp1_grafana_proxy"
  role             = aws_iam_role.lambda.arn
  handler          = "grafana_proxy.handler"
  runtime          = "python3.12"
  source_code_hash = data.archive_file.lambda_zip.output_base64sha256
  timeout          = 30

  environment {
    variables = {
      TABLE_NAME = var.table_name
    }
  }
}

resource "aws_lambda_permission" "public_url" {
  statement_id           = "FunctionURLAllowPublicAccess"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.grafana_proxy.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_function_url" "grafana_proxy" {
  function_name      = aws_lambda_function.grafana_proxy.function_name
  authorization_type = "NONE"

  cors {
    allow_origins = ["*"]
    allow_methods = ["GET"]
    allow_headers = ["content-type"]
    max_age       = 86400
  }
}

output "function_url" {
  value       = aws_lambda_function_url.grafana_proxy.function_url
  description = "Configure this URL as the Grafana Infinity data source endpoint"
}
