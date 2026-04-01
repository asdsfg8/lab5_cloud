terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0" # Семантичне версіонування: дозволяє оновлення в межах 5.x
    }
  }

  backend "s3" {
    bucket  = "tf-state-lab4-shevchuk-maksym-21"
    key     = "envs/dev/terraform.tfstate"
    region  = "eu-central-1"
    encrypt = true

    # Нативне блокування S3 (замінює потребу в DynamoDB для Terraform >= 1.10.0)
    use_lockfile = true
  }
}