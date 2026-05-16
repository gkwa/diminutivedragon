resource "grafana_data_source" "infinity" {
  type = "yesoreyeram-infinity-datasource"
  name = "DynamoDB Temps"

  http_headers = {
    "x-api-key" = module.grafana_lambda.api_key
  }
}
