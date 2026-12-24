#!/usr/bin/env bash
# One-time AWS setup for nightly.sh: a private bucket, and a user that can only back up to it.
# Run it where the AWS CLI is signed in: scripts/setup-s3.sh <bucket> <region>
set -euo pipefail
bucket=${1:?bucket name} region=${2:?region} user=$1

location=()
[ "$region" = us-east-1 ] || location=(--create-bucket-configuration "LocationConstraint=$region")
aws s3api create-bucket --bucket "$bucket" --region "$region" ${location[@]+"${location[@]}"} >/dev/null
aws s3api put-public-access-block --bucket "$bucket" --region "$region" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$bucket" --region "$region" --versioning-configuration Status=Enabled
aws s3api put-bucket-lifecycle-configuration --bucket "$bucket" --region "$region" --lifecycle-configuration '{
  "Rules": [{
    "ID": "keep-deleted-files-30-days", "Status": "Enabled", "Filter": {},
    "NoncurrentVersionExpiration": {"NoncurrentDays": 30},
    "Expiration": {"ExpiredObjectDeleteMarker": true},
    "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 7}
  }]}' >/dev/null

aws iam create-user --user-name "$user" >/dev/null
# No DeleteObjectVersion: a leaked key can hide files but cannot destroy the kept versions.
aws iam put-user-policy --user-name "$user" --policy-name backup --policy-document '{
  "Version": "2012-10-17",
  "Statement": [
    {"Effect": "Allow", "Action": "s3:ListBucket", "Resource": "arn:aws:s3:::'"$bucket"'"},
    {"Effect": "Allow", "Action": ["s3:PutObject", "s3:DeleteObject"], "Resource": "arn:aws:s3:::'"$bucket"'/workspace/*"}
  ]}'
echo "Ready: bucket $bucket, user $user. Create an access key for $user and save it in aws/credentials on the server."
