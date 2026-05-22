"""list — list AWS resources by type, filter by tag / missing-tag."""
import boto3
from botocore.exceptions import ClientError

from commands._common import parse_kv, tags_to_dict, tags_match


def _list_ec2(want, missing):
    """List EC2 instances matching tag filters.

    Returns:
        list of (instance_id, instance_type, state, tags_dict) tuples
    """
    ec2 = boto3.client("ec2")
    rows = []
    paginator = ec2.get_paginator("describe_instances")
    for page in paginator.paginate():
        for reservation in page["Reservations"]:
            for inst in reservation["Instances"]:
                state = inst["State"]["Name"]
                if state in ("terminated", "shutting-down"):
                    continue
                tags = tags_to_dict(inst.get("Tags", []))
                if tags_match(tags, want, missing):
                    rows.append((inst["InstanceId"], inst["InstanceType"], state, tags))
    return rows


def _list_rds(want, missing):
    """List RDS DB instances matching tag filters.

    Returns:
        list of (db_id, db_class, db_status, tags_dict) tuples
    """
    rds = boto3.client("rds")
    rows = []
    paginator = rds.get_paginator("describe_db_instances")
    for page in paginator.paginate():
        for db in page["DBInstances"]:
            tag_list = rds.list_tags_for_resource(ResourceName=db["DBInstanceArn"])["TagList"]
            tags = tags_to_dict(tag_list)
            if tags_match(tags, want, missing):
                rows.append((db["DBInstanceIdentifier"], db["DBInstanceClass"], db["DBInstanceStatus"], tags))
    return rows


def _list_s3(want, missing):
    """List S3 buckets matching tag filters.

    Returns:
        list of (bucket_name, "bucket", "active", tags_dict) tuples
    """
    s3 = boto3.client("s3")
    rows = []
    buckets = s3.list_buckets().get("Buckets", [])
    for bucket in buckets:
        name = bucket["Name"]
        try:
            tag_list = s3.get_bucket_tagging(Bucket=name)["TagSet"]
            tags = tags_to_dict(tag_list)
        except ClientError:
            tags = {}
        if tags_match(tags, want, missing):
            rows.append((name, "bucket", "active", tags))
    return rows


def _list_volume(want, missing):
    """List EBS volumes matching tag filters.

    Returns:
        list of (volume_id, "<type>-<size>GB", state, tags_dict) tuples
    """
    ec2 = boto3.client("ec2")
    rows = []
    paginator = ec2.get_paginator("describe_volumes")
    for page in paginator.paginate():
        for vol in page["Volumes"]:
            tags = tags_to_dict(vol.get("Tags", []))
            if tags_match(tags, want, missing):
                label = f"{vol['VolumeType']}-{vol['Size']}GB"
                rows.append((vol["VolumeId"], label, vol["State"], tags))
    return rows


DISPATCH = {
    "ec2": _list_ec2,
    "rds": _list_rds,
    "s3": _list_s3,
    "volume": _list_volume,
}


def run(args):
    """Entry point called by costctl.py."""
    want = [parse_kv(t) for t in args.tag]
    missing = list(args.missing_tag)

    rows = DISPATCH[args.type](want, missing)

    tag_str = ", ".join(f"{k}={v}" for k, v in want)
    miss_str = ", ".join(f"missing:{k}" for k in missing)
    filters = " ".join(filter(None, [tag_str, miss_str])) or "(no filter)"
    print(f"{args.type.upper()} {filters} — {len(rows)} found:")
    print("-" * 78)
    for row in rows:
        rid, rtype, state, tags = row
        tag_display = ", ".join(f"{k}={v}" for k, v in tags.items())
        print(f"  {rid:<30} {rtype:<15} {state:<15} {tag_display}")
