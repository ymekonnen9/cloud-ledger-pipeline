output "api_id" {
  description = "ID of the transfers REST API."
  value       = aws_api_gateway_rest_api.transfers.id
}

output "invoke_url" {
  description = "Base invoke URL for the deployed stage."
  value       = aws_api_gateway_stage.stage.invoke_url
}

output "transfers_endpoint_url" {
  description = "Full POST endpoint URL for /transfers."
  value       = "${aws_api_gateway_stage.stage.invoke_url}/transfers"
}