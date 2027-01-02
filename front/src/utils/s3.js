import { S3Client } from '@aws-sdk/client-s3'

let _s3Client = null

export async function getS3Client(config) {
  if (_s3Client) return _s3Client
  _s3Client = new S3Client({
    region: config.region,
    endpoint: config.endpointUrl,
    credentials: {
      accessKeyId: config.accessKeyId,
      secretAccessKey: config.secretAccessKey
    },
    forcePathStyle: config.pathStyleAccess
  })
  return _s3Client
}

export function resetS3Client() {
  _s3Client = null
}