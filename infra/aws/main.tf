# Frogger AWS skeleton — PREPARED ONLY. Do not apply without Howard's
# explicit go-ahead and a reviewed plan. No resources are declared active.
terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

variable "region" { default = "us-east-1" } # Kansas City: us-east-1 or us-east-2; decide at go time
variable "env" { default = "pilot" }

provider "aws" { region = var.region }

# --- Planned (commented until go) -------------------------------------------
# resource "aws_s3_bucket" "app" { bucket = "frogger-app-${var.env}" }
# resource "aws_cloudfront_distribution" "app" { ... }
# resource "aws_dynamodb_table" "trips" { billing_mode = "PAY_PER_REQUEST" ... }
# resource "aws_cognito_user_pool" "users" { name = "frogger-${var.env}" }
# resource "aws_lambda_function" "dispatch" { ... }
# resource "aws_apigatewayv2_api" "api" { ... }
# resource "aws_lambda_function" "stripe_webhook" { ... }
