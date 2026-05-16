resource "grafana_data_source" "infinity" {
  type = "yesoreyeram-infinity-datasource"
  name = "DynamoDB Temps"

  json_data_encoded = jsonencode({
    httpHeaderName1 = "x-api-key"
  })

  secure_json_data_encoded = jsonencode({
    httpHeaderValue1 = module.grafana_lambda.api_key
  })
}
