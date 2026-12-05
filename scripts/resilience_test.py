#!/usr/bin/env python3
"""Terminate one healthy Auto Scaling instance and measure ALB recovery."""

import argparse
import json
import math
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def aws_json(region, *arguments):
    result = subprocess.run(
        ["aws", "--region", region, *arguments],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def sample_request(url):
    started = time.monotonic()
    try:
        with urlopen(url, timeout=5) as response:
            status = response.status
    except HTTPError as error:
        status = error.code
    except (TimeoutError, URLError):
        status = 0
    return status, (time.monotonic() - started) * 1000


def percentile(values, percentile_value):
    ordered = sorted(values)
    if not ordered:
        return None
    return ordered[max(0, math.ceil(percentile_value * len(ordered)) - 1)]


def choose_instance(group, target_health):
    in_service = {
        instance["InstanceId"]
        for instance in group["Instances"]
        if instance["LifecycleState"] == "InService"
    }
    healthy_targets = {
        target["Target"]["Id"]
        for target in target_health
        if target["TargetHealth"]["State"] == "healthy"
    }
    candidates = sorted(in_service & healthy_targets)
    if len(in_service) < 2 or len(healthy_targets) < 2 or not candidates:
        raise RuntimeError(
            "Refusing to terminate an instance: at least two in-service "
            "instances and two healthy targets are required."
        )
    return candidates[0], len(in_service), len(healthy_targets)


def describe_group(region, name):
    response = aws_json(
        region,
        "autoscaling",
        "describe-auto-scaling-groups",
        "--auto-scaling-group-names",
        name,
    )
    groups = response["AutoScalingGroups"]
    if not groups:
        raise RuntimeError(f"Auto Scaling group not found: {name}")
    return groups[0]


def describe_targets(region, target_group_arn):
    response = aws_json(
        region,
        "elbv2",
        "describe-target-health",
        "--target-group-arn",
        target_group_arn,
    )
    return response["TargetHealthDescriptions"]


def collect_samples(url, count, interval):
    samples = []
    for index in range(count):
        samples.append(sample_request(url))
        if index + 1 < count:
            time.sleep(interval)
    return samples


def print_metrics(label, samples):
    successful = [latency for status, latency in samples if 200 <= status < 300]
    errors = len(samples) - len(successful)
    if successful:
        average = sum(successful) / len(successful)
        p95 = percentile(successful, 0.95)
        print(
            f"{label}: {len(successful)}/{len(samples)} successful; "
            f"mean={average:.1f} ms, p95={p95:.1f} ms; errors={errors}"
        )
    else:
        print(f"{label}: 0/{len(samples)} successful; errors={errors}")


def run_test(args):
    baseline = collect_samples(args.url, args.samples, args.interval)
    print_metrics("Before failure", baseline)
    if not any(200 <= status < 300 for status, _ in baseline):
        raise RuntimeError("The ALB did not return a successful baseline response.")

    group = describe_group(args.region, args.autoscaling_group)
    healthy_targets = describe_targets(args.region, args.target_group_arn)
    instance_id, in_service_count, healthy_count = choose_instance(
        group, healthy_targets
    )

    print(
        f"Selected {instance_id}; {in_service_count} in-service instances and "
        f"{healthy_count} healthy targets were observed."
    )
    if not args.yes:
        answer = input(
            f"Terminate {instance_id} and wait for Auto Scaling recovery? [y/N] "
        )
        if answer.strip().lower() not in ("y", "yes"):
            print("Cancelled without terminating an instance.")
            return

    started = time.monotonic()
    subprocess.run(
        [
            "aws",
            "--region",
            args.region,
            "autoscaling",
            "terminate-instance-in-auto-scaling-group",
            "--instance-id",
            instance_id,
            "--no-should-decrement-desired-capacity",
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    failures = 0
    first_failure = None
    first_recovered_request = None
    recovery_deadline = started + args.timeout
    recovered = False
    while time.monotonic() < recovery_deadline:
        status, _ = sample_request(args.url)
        now = time.monotonic()
        if 200 <= status < 300:
            if first_failure is not None and first_recovered_request is None:
                first_recovered_request = now
        else:
            failures += 1
            if first_failure is None:
                first_failure = now

        group = describe_group(args.region, args.autoscaling_group)
        targets = describe_targets(args.region, args.target_group_arn)
        current_instances = sum(
            instance["LifecycleState"] == "InService"
            for instance in group["Instances"]
        )
        current_healthy = sum(
            target["TargetHealth"]["State"] == "healthy" for target in targets
        )
        if (
            current_instances >= in_service_count
            and current_healthy >= healthy_count
        ):
            recovered = True
            break
        time.sleep(args.interval)

    recovery_seconds = time.monotonic() - started
    if recovered:
        after = collect_samples(args.url, args.samples, args.interval)
        print_metrics("After recovery", after)
    else:
        print(f"After recovery: not reached within {args.timeout} seconds")

    if first_failure is None:
        print(
            "Observed request interruption: none; targets restored in "
            f"{recovery_seconds:.1f} s"
        )
    elif first_recovered_request is None:
        print(
            "Observed request interruption: at least "
            f"{time.monotonic() - first_failure:.1f} s"
        )
    else:
        print(
            "Observed request interruption: "
            f"{first_recovered_request - first_failure:.1f} s"
        )
    print(f"Auto Scaling and target recovery time: {recovery_seconds:.1f} s")
    print(f"Failed requests during recovery: {failures}")
    if not recovered:
        raise RuntimeError(
            f"Auto Scaling and target health did not recover within {args.timeout} seconds."
        )


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="ALB application URL.")
    parser.add_argument("--region", required=True, help="AWS region for the resources.")
    parser.add_argument("--autoscaling-group", required=True)
    parser.add_argument("--target-group-arn", required=True)
    parser.add_argument(
        "--samples",
        type=int,
        default=5,
        help="Samples before and after (default: 5).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=1.0,
        help="Seconds between samples (default: 1).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=600,
        help="Maximum recovery wait in seconds (default: 600).",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip confirmation before instance termination.",
    )
    args = parser.parse_args()
    if args.samples < 1 or args.interval <= 0 or args.timeout <= 0:
        parser.error(
            "--samples must be positive; --interval and --timeout "
            "must be greater than zero."
        )
    return args


if __name__ == "__main__":
    try:
        run_test(parse_args())
    except (RuntimeError, subprocess.CalledProcessError, KeyError, json.JSONDecodeError) as error:
        print(f"Resilience test failed: {error}", file=sys.stderr)
        sys.exit(1)
