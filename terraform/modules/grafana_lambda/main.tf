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

  tags = {
    Project = "diminutivedragon"
  }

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

resource "random_password" "api_key" {
  length  = 32
  special = false
}

resource "aws_lambda_function" "grafana_proxy" {
  filename         = data.archive_file.lambda_zip.output_path
  function_name    = "temp1_grafana_proxy"
  role             = aws_iam_role.lambda.arn
  handler          = "grafana_proxy.handler"
  runtime          = "python3.12"
  source_code_hash = data.archive_file.lambda_zip.output_base64sha256
  timeout          = 60
  memory_size      = 1024

  environment {
    variables = {
      TABLE_NAME = var.table_name
      API_KEY    = random_password.api_key.result
    }
  }

  tags = {
    Project = "diminutivedragon"
  }
}

resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.grafana_proxy.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.grafana_proxy.execution_arn}/*/*"
}

resource "aws_apigatewayv2_api" "grafana_proxy" {
  name          = "temp1_grafana_proxy"
  protocol_type = "HTTP"

  cors_configuration {
    allow_origins = ["*"]
    allow_methods = ["GET", "OPTIONS"]
    allow_headers = ["content-type"]
    max_age       = 86400
  }

  tags = {
    Project = "diminutivedragon"
  }
}

resource "aws_apigatewayv2_integration" "grafana_proxy" {
  api_id                 = aws_apigatewayv2_api.grafana_proxy.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.grafana_proxy.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "grafana_proxy" {
  api_id    = aws_apigatewayv2_api.grafana_proxy.id
  route_key = "GET /"
  target    = "integrations/${aws_apigatewayv2_integration.grafana_proxy.id}"
}

resource "aws_apigatewayv2_stage" "grafana_proxy" {
  api_id      = aws_apigatewayv2_api.grafana_proxy.id
  name        = "$default"
  auto_deploy = true

  tags = {
    Project = "diminutivedragon"
  }
}

output "api_key" {
  value     = random_password.api_key.result
  sensitive = true
}

output "function_url" {
  value       = aws_apigatewayv2_stage.grafana_proxy.invoke_url
  description = "Configure this URL as the Grafana Infinity data source endpoint"
}
