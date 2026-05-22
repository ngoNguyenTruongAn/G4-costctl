"""clean — (stretch) bulk terminate resources matching a tag."""
import boto3

from commands._common import parse_kv


def _find_targets(tag_key, tag_val):
    """Return {"ec2": [...], "volume": [...]} matching tag in non-terminal state."""
    ec2 = boto3.client("ec2")
    result = {"ec2": [], "volume": []}

    # Find EC2 instances
    paginator = ec2.get_paginator("describe_instances")
    filters = [{"Name": f"tag:{tag_key}", "Values": [tag_val]}]
    for page in paginator.paginate(Filters=filters):
        for reservation in page["Reservations"]:
            for inst in reservation["Instances"]:
                state = inst["State"]["Name"]
                if state not in ("terminated", "shutting-down"):
                    result["ec2"].append(inst["InstanceId"])

    # Find available EBS volumes
    vol_paginator = ec2.get_paginator("describe_volumes")
    vol_filters = [
        {"Name": f"tag:{tag_key}", "Values": [tag_val]},
        {"Name": "status", "Values": ["available"]},
    ]
    for page in vol_paginator.paginate(Filters=vol_filters):
        for vol in page["Volumes"]:
            result["volume"].append(vol["VolumeId"])

    return result


def run(args):
    """Entry point."""
    tag_key, tag_val = parse_kv(args.tag)
    targets = _find_targets(tag_key, tag_val)

    ec2_ids = targets["ec2"]
    vol_ids = targets["volume"]
    total = len(ec2_ids) + len(vol_ids)

    if total == 0:
        print("Nothing to clean.")
        return

    print(f"Found {len(ec2_ids)} EC2 instance(s) and {len(vol_ids)} volume(s) matching {args.tag}")
    for iid in ec2_ids:
        print(f"  EC2: {iid}")
    for vid in vol_ids:
        print(f"  Volume: {vid}")

    if not args.apply:
        print(f"(dry-run — pass --apply to actually terminate {total} resource(s))")
        return

    ec2 = boto3.client("ec2")
    if ec2_ids:
        ec2.terminate_instances(InstanceIds=ec2_ids)
        for iid in ec2_ids:
            print(f"Terminated EC2 {iid}")

    for vid in vol_ids:
        ec2.delete_volume(VolumeId=vid)
        print(f"Deleted volume {vid}")
