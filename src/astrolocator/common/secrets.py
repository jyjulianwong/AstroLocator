"""Secrets for the deployed Lambdas: a value from the environment, else an SSM parameter."""

from functools import lru_cache


@lru_cache(maxsize=16)
def _ssm_value(parameter: str, region: str) -> str:
    import boto3  # in the Lambda runtime; imported lazily so local code never needs AWS

    client = boto3.client("ssm", region_name=region)
    response = client.get_parameter(Name=parameter, WithDecryption=True)
    return str(response["Parameter"]["Value"])


def resolve_secret(value: str, ssm_parameter: str, region: str) -> str:
    """`value` wins (local development); otherwise read `ssm_parameter` (cached per container)."""
    if value or not ssm_parameter:
        return value
    fetched = _ssm_value(ssm_parameter, region)
    # Terraform stores "unset" for a provider that has no key (SecureStrings can't be empty).
    return "" if fetched == "unset" else fetched
