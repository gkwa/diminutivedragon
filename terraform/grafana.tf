resource "grafana_data_source" "infinity" {
  type = "yesoreyeram-infinity-datasource"
  name = "DynamoDB Temps"
  url  = module.grafana_lambda.function_url

  http_headers = {
    "x-api-key" = module.grafana_lambda.api_key
  }
}
