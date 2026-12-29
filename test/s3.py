"""`aws s3` against a store that remembers: what is printed, sent, and left on the disk.

    gen/py test/s3.py [--show N] [REGEX]
"""
import email.utils, xml.sax.saxutils
import by_hand, hashlib
from by_hand import *

T0 = 1577836800
esc = lambda s: xml.sax.saxutils.escape(s)
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')


class Store:
    """Enough of S3: `seed` is {bucket: {key: (body, headers, time)}}, `faults` {(method, path start): answer}."""
    seed, faults = {}, {}
    def __init__(self):
        self.buckets = {b: dict(o) for b, o in self.seed.items()}
        self.uploads = {}
    def error(self, status, code, message='', more=''): return status, XML, f'<Error><Code>{code}</Code><Message>{message or code}</Message>{more}</Error>'.encode()
    def __call__(self, method, path, headers, body):
        for (m, start), answer in self.faults.items():
            if m == method and path.startswith(start): return answer
        p, _, q = path.partition('?')
        q = dict(urllib.parse.parse_qsl(q, keep_blank_values=True))
        bucket, _, key = urllib.parse.unquote(p[1:]).partition('/')
        if not bucket: return self.list_buckets(q)
        if method == 'PUT' and not key: self.buckets[bucket] = {}; return 200, {'Location': '/' + bucket}, b''
        if bucket not in self.buckets: return self.error(404, 'NoSuchBucket', 'The specified bucket does not exist', f'<BucketName>{bucket}</BucketName>') if method != 'HEAD' else (404, {}, b'')
        own = self.buckets[bucket]
        if not key:
            if method == 'DELETE': 
                if own: return self.error(409, 'BucketNotEmpty', 'The bucket you tried to delete is not empty')
                del self.buckets[bucket]; return 204, {}, b''
            return self.list(own, bucket, q)
        if method in ('GET', 'HEAD'): return self.get(own, key, q, headers, method)
        if method == 'DELETE':
            if 'uploadId' in q: self.uploads.pop(q['uploadId'], None)
            else: own.pop(key, None)
            return 204, {}, b''
        if method == 'POST' and 'uploads' in q:
            name = 'u1' if key == 'big.bin' else 'u-' + hashlib.md5(key.encode()).hexdigest(); self.uploads[name] = {}
            return 200, XML, f'<InitiateMultipartUploadResult><UploadId>{name}</UploadId></InitiateMultipartUploadResult>'.encode()
        if method == 'POST':
            own[key] = b''.join(v for _, v in sorted(self.uploads.pop(q['uploadId']).items())), {}, T0
            return 200, XML, b'<CompleteMultipartUploadResult><ETag>"m"</ETag></CompleteMultipartUploadResult>'
        if 'tagging' in q: return 200, {}, b''
        source = headers.get('x-amz-copy-source')
        if source:
            b, _, k = urllib.parse.unquote(source).lstrip('/').partition('/')
            if k not in self.buckets.get(b, {}): return self.error(404, 'NoSuchKey')
            data, had, _ = self.buckets[b][k]
            if 'partNumber' in q:
                a, z = map(int, headers['x-amz-copy-source-range'][6:].split('-'))
                self.uploads[q['uploadId']][int(q['partNumber'])] = data[a:z + 1]
                return 200, XML, f'<CopyPartResult><ETag>"p{q["partNumber"]}"</ETag></CopyPartResult>'.encode()
            own[key] = data, had, T0
            return 200, XML, b'<CopyObjectResult><ETag>"c"</ETag></CopyObjectResult>'
        if 'partNumber' in q:
            self.uploads[q['uploadId']][int(q['partNumber'])] = body
            return 200, {'ETag': f'"p{q["partNumber"]}"', 'x-amz-checksum-crc64nvme': headers.get('x-amz-checksum-crc64nvme') or 'x'}, b''
        own[key] = body, {}, T0
        return 200, {'ETag': '"e"'}, b''
    def list_buckets(self, q):
        rows = ''.join(f'<Bucket><Name>{b}</Name><CreationDate>{iso(T0)}</CreationDate></Bucket>' for b in self.buckets if b.startswith(q.get('prefix', '')))
        return 200, XML, f'<ListAllMyBucketsResult><Buckets>{rows}</Buckets></ListAllMyBucketsResult>'.encode()
    def list(self, own, bucket, q):
        prefix, cut, most = q.get('prefix', ''), q.get('delimiter', ''), int(q.get('max-keys') or 1000)
        rows, seen = [], set()
        for k in sorted(own):
            if not k.startswith(prefix) or k <= q.get('continuation-token', ''): continue
            rest = k[len(prefix):]
            if cut and cut in rest:
                f = prefix + rest.split(cut)[0] + cut
                if f not in seen: seen.add(f); rows.append((k, f'<CommonPrefixes><Prefix>{self.name(f, q)}</Prefix></CommonPrefixes>'))
                continue
            data, had, at = own[k]
            rows.append((k, f'<Contents><Key>{self.name(k, q)}</Key><LastModified>{iso(at)}</LastModified><ETag>"e"</ETag><Size>{len(data)}</Size><StorageClass>{had.get("x-amz-storage-class", "STANDARD")}</StorageClass></Contents>'))
        more = len(rows) > most; rows = rows[:most]
        token = f'<NextContinuationToken>{esc(rows[-1][0])}</NextContinuationToken>' if more else ''
        return 200, XML, f'<ListBucketResult><Name>{bucket}</Name><EncodingType>url</EncodingType><IsTruncated>{str(more).lower()}</IsTruncated>{token}{"".join(r for _, r in rows)}</ListBucketResult>'.encode()
    def name(self, k, q): return urllib.parse.quote(k, safe='/') if q.get('encoding-type') == 'url' else esc(k)
    def get(self, own, key, q, headers, method):
        if 'tagging' in q: return 200, XML, b'<Tagging><TagSet><Tag><Key>a b</Key><Value>c/d+</Value></Tag></TagSet></Tagging>'
        if key not in own: return (404, {}, b'') if method == 'HEAD' else self.error(404, 'NoSuchKey', 'The specified key does not exist.')
        data, had, at = own[key]
        out = {'ETag': '"e"', 'Last-Modified': email.utils.formatdate(at, usegmt=True), 'Content-Type': 'binary/octet-stream', 'Accept-Ranges': 'bytes', **had}
        if headers.get('Range'):
            a, z = headers['Range'][6:].split('-'); a = int(a); z = int(z) if z else len(data) - 1
            return 206, {**out, 'Content-Range': f'bytes {a}-{z}/{len(data)}'}, data[a:z + 1]
        if method == 'HEAD': return 200, {**out, 'X-Length': str(len(data))}, data
        return 200, out, data


MB = 1024 * 1024
rng = random.Random(5)
BIG = rng.randbytes(9 * MB + 5)
O = lambda body, at=T0, **h: (body, {k.replace('_', '-'): v for k, v in h.items()}, at)
SEED = {'bkt': {'a.txt': O(b'hello'), 'dir/b.txt': O(b'bee', T0 + 100), 'dir/c.html': O(b'<p>'), 'dir/sub/d e+f%.bin': O(bytes(range(256)) * 8), 'dir/': O(b''), 'dir/é.json': O(b'{}'), 'empty': O(b''), 'x/../../up': O(b'up'), 'a.txt2': O(b'two')},
        'cold': {'g/ice': O(b'ice', x_amz_storage_class='GLACIER'), 'g/thawed': O(b'thaw', x_amz_storage_class='GLACIER', x_amz_restore='ongoing-request="false"'), 'g/warm': O(b'warm')},
        'meta': {'m': O(b'meta', Cache_Control='no-cache', Content_Language='en', x_amz_meta_a='1', Content_Type='text/x'), 'big': O(BIG, Content_Type='image/png', x_amz_meta_z='y', Content_Disposition='inline'), 'two': O(BIG[:8 * MB])},
        'void': {}, 'other-bkt': {'dir/b.txt': O(b'bee', T0 - 100), 'dir/zzz': O(b'old')}}
LOCAL = [('work/f.txt', b'file', T0), ('work/d/one.txt', b'1', T0), ('work/d/two.html', b'22', T0 + 50), ('work/d/sub/three.tar.gz', b'333', T0), ('work/d/sub/é f+.JPG', b'4', T0), ('work/d/none', b'', T0), ('work/d-x/y', b'y', T0),
         ('work/link', lambda p: os.symlink('f.txt', p)), ('work/d/ln', lambda p: os.symlink('../f.txt', p)), ('work/d/dangling', lambda p: os.symlink('nowhere', p)), ('work/d/pipe', lambda p: os.mkfifo(p)), ('work/d/dirlink', lambda p: os.symlink('../d-x', p))]
CLEAN = [x for x in LOCAL if x[0].split('/')[-1] not in ('dangling', 'pipe')]
SAME = [('work/dir/b.txt', b'bee', T0 + 100), ('work/dir/c.html', b'<P>', T0 + 5), ('work/dir/sub/d e+f%.bin', bytes(range(256)) * 8, T0 - 5), ('work/dir/extra', b'more', T0), ('work/dir/sub/also', b'x', T0)]
LARGE = [('work/big.bin', BIG, T0), ('work/at', BIG[:8 * MB], T0), ('work/under', BIG[:8 * MB - 1], T0), ('work/steps', BIG[:700000], T0)]
CONF = lambda text: ('.aws/config', b'[default]\ns3 =\n' + text, T0)
SMALL = CONF(b'  multipart_threshold = 5MB\n  multipart_chunksize = 5MB\n  max_concurrent_requests = 1\n')


def cases():
    """Words, files, environment and what the store has and gets wrong."""
    def c(line, files=(), env={}, faults={}, seed=SEED, region='us-east-1'):
        return shlex.split(line) + (['--region', region] if region else []), list(files), env, faults, seed
    deny = (403, XML, b'<Error><Code>AccessDenied</Code><Message>Access Denied</Message></Error>')
    # Listing, buckets, links.
    for x in ('', 's3://', 's3://bkt', 's3://bkt/', 's3://bkt/dir', 's3://bkt/dir/', 's3://bkt/nope', 's3://void', 's3://void/x', 's3://none', 'bkt', 'bkt/a.txt', 's3://bkt --recursive', 's3://bkt/dir --recursive --human-readable --summarize', 's3://meta --human-readable', 's3://meta --summarize',
              's3://bkt --page-size 2', 's3://bkt --recursive --page-size 1 --summarize', 's3://bkt --request-payer', '--bucket-name-prefix b', '--bucket-region us-east-1', 's3://bkt --request-payer nope', 's3://bkt extra', '--page-size x', 's3://bkt/nope --summarize', 's3://void --summarize --human-readable'): yield c('s3 ls ' + x)
    yield c('s3 ls s3://bkt/dir/', env={'TZ': 'Asia/Kolkata'}); yield c('s3 ls', env={'TZ': 'America/New_York'}); yield c('s3 ls', region=None); yield c('s3 ls', env={'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''}); yield c('s3 ls s3://bkt', faults={('GET', '/bkt'): deny})
    yield c('s3 ls s3://arn:aws:s3-object-lambda:us-west-2:123456789012:accesspoint/x/k'); yield c('s3 ls s3://arn:aws:s3-outposts:us-west-2:123456789012:outpost/op-1/bucket/b')
    for x in ('mb s3://new', 'mb s3://new --region eu-west-1', 'mb new', 'mb s3://new--x-s3', 'mb', 'mb s3://Bad_Name!', 'rb s3://void', 'rb s3://bkt', 'rb s3://bkt --force', 'rb void', 'rb s3://bkt/key', 'rb s3://none', 'rb s3://none --force', 'website s3://bkt --index-document i.html --error-document e.html', 'website s3://bkt/', 'website s3://none', 'website',
              'presign s3://bkt/a.txt', 'presign s3://bkt/a.txt --expires-in 60', "presign 's3://bkt/dir/é +%.txt'", 'presign bkt/x', 'presign s3://bkt', 'presign s3://bkt/x --expires-in x', 'presign s3://bkt/x --no-sign-request', '', 'nope'): yield c('s3 ' + x)
    yield c('s3 presign s3://bkt/x', env={'AWS_SESSION_TOKEN': 'to/ken'}); yield c('s3 mb s3://new', region=None); yield c('s3 mb s3://new', faults={('PUT', '/new'): deny}); yield c('s3 rb s3://bkt --force', faults={('DELETE', '/bkt/dir/c'): deny})
    # One file.
    for x in ('f.txt s3://bkt', 'f.txt s3://bkt/', 'f.txt s3://bkt/new.txt', 'f.txt s3://bkt/dir/', './d/../f.txt s3://bkt/q', 'link s3://bkt/', 'link s3://bkt/ --no-follow-symlinks', 'd/none s3://bkt/', 'd/two.html s3://bkt/', 'd/two.html s3://bkt/ --no-guess-mime-type', 'd/two.html s3://bkt/ --content-type a/b',
              'd/sub/three.tar.gz s3://bkt/', "'d/sub/é f+.JPG' s3://bkt/", 'd s3://bkt/', 'd/pipe s3://bkt/', 'd/dangling s3://bkt/', 'missing s3://bkt/', 'f.txt s3://none/x', 'f.txt f2.txt', 'f.txt', 'f.txt s3://bkt a',
              's3://bkt/a.txt .', 's3://bkt/a.txt out', 's3://bkt/a.txt new/deep/out', 's3://bkt/a.txt d', 's3://bkt/a.txt d/', 's3://bkt/empty .', 's3://bkt/none .', 's3://bkt .', 's3://bkt/dir .', 's3://none/a .', "'s3://bkt/dir/sub/d e+f%.bin' x", 's3://bkt/a.txt f.txt', 's3://bkt/a.txt /dev/null', 's3://bkt/a.txt f.txt/x',
              's3://bkt/a.txt s3://other-bkt', 's3://bkt/a.txt s3://bkt/b', 's3://bkt/a.txt s3://bkt/a.txt', "'s3://bkt/dir/sub/d e+f%.bin' 's3://bkt/é ?+%'", 's3://bkt/none s3://bkt/b', 's3://meta/m s3://bkt/m', 's3://cold/g/ice .', 's3://cold/g/ice s3://bkt/', 's3://cold/g/ice . --force-glacier-transfer', 's3://cold/g/ice . --ignore-glacier-warnings', 's3://cold/g/thawed .'):
        yield c('s3 cp ' + x, LOCAL)
        if ' ' in x and not x.endswith('a'): yield c('s3 mv ' + x, LOCAL)
    opts = ('--dryrun', '--quiet', '--only-show-errors', '--no-progress', '--acl public-read', '--storage-class STANDARD_IA', '--storage-class X', '--grants read=uri=http://x full=id=1', '--grants bad', '--grants x=y', '--metadata a=b,C=d', '--metadata {"k":"v"}', '--metadata x', '--cache-control no-store --content-encoding gzip --content-language de --content-disposition inline', '--expires 2030-01-01T00:00:00Z', '--expires nodate', '--website-redirect /x',
            '--sse', '--sse AES256', '--sse aws:kms --sse-kms-key-id k', '--sse-c AES256 --sse-c-key 0123456789abcdef0123456789abcdef', '--sse-c', '--sse-c-key x', '--request-payer', '--checksum-algorithm SHA256', '--checksum-algorithm CRC32', '--checksum-mode ENABLED', '--copy-props none', '--copy-props metadata-directive', '--copy-props default', '--metadata-directive REPLACE', '--metadata-directive COPY --metadata a=b',
            '--sse-c-copy-source AES256 --sse-c-copy-source-key 0123456789abcdef0123456789abcdef', '--content-type x/y', '--source-region eu-west-1', '--expected-size 5', '--exclude *', '--exclude * --include *.txt', '--include x', '--bogus', '--recursive', '--page-size 1', '--no-follow-symlinks --follow-symlinks', '--validate-same-s3-paths')
    for o in opts:
        if '--source-region' in o: yield c(f's3 cp f.txt s3://bkt/n {o}', LOCAL); continue
        for x in ('f.txt s3://bkt/n', 's3://bkt/a.txt out', 's3://meta/m s3://bkt/n'): yield c(f's3 cp {x} ' + shlex.join(o.split(' ')), LOCAL)
    for x in ('f.txt s3://bkt/f.txt --dryrun', 's3://bkt/a.txt s3://arn:aws:s3:us-west-2:123456789012:accesspoint/ap/a.txt --dryrun', 's3://bkt/a.txt s3://b-s3alias/a.txt --dryrun', 's3://bkt/dir s3://bkt/dir --recursive'): yield c('s3 mv ' + x, LOCAL)
    for m, p, x in (('PUT', '/bkt', 'cp f.txt s3://bkt/n'), ('PUT', '/bkt', 'mv f.txt s3://bkt/n'), ('GET', '/bkt', 'cp s3://bkt/a.txt o'), ('HEAD', '/bkt', 'cp s3://bkt/a.txt o'), ('DELETE', '/bkt', 'mv s3://bkt/a.txt o'), ('DELETE', '/bkt', 'mv s3://bkt/a.txt s3://bkt/o'), ('PUT', '/bkt', 'cp s3://bkt/a.txt s3://bkt/o'), ('GET', '/bkt', 'cp s3://bkt . --recursive'), ('DELETE', '/bkt', 'rm s3://bkt/a.txt')):
        yield c('s3 ' + x, LOCAL, faults={(m, p): deny}); yield c('s3 ' + x, LOCAL, faults={(m, p): (503, XML, b'')})
    for e in ({'AWS_ACCESS_KEY_ID': '', 'AWS_SECRET_ACCESS_KEY': ''},):
        for x in ('cp f.txt s3://bkt', 'cp s3://bkt/a.txt o', 'rm s3://bkt/a.txt', 'cp f.txt s3://bkt --no-sign-request'): yield c('s3 ' + x, LOCAL, e)
    # Streams.
    for x, given in (('cp - s3://bkt/in', b'from input'), ('cp - s3://bkt/', b'zz'), ('cp - s3://bkt/in', b''), ('cp - s3://bkt/in --expected-size 10', b'0123456789'), ('cp s3://bkt/a.txt -', b''), ('cp s3://bkt/none -', b''), ('cp s3://meta/big -', b''), ('cp - s3://bkt/in', BIG), ('mv - s3://bkt/x', b''), ('cp - s3://bkt/x --recursive', b''), ('sync - s3://bkt', b''), ('cp - -', b''), ('cp - s3://none/in', b'abc')):
        yield c('s3 ' + x, [('stdin', given)])
    # Many files.
    for x in ('cp d s3://void --recursive', 'cp d s3://void/p --recursive', 'cp d/ s3://void/p/ --recursive', 'cp . s3://void --recursive --exclude * --include d/*', 'cp d s3://void --recursive --no-follow-symlinks', 'cp d s3://void --recursive --exclude sub/* --exclude *.html', 'cp d s3://void --recursive --dryrun', 'cp d s3://void --recursive --quiet', 'cp d s3://void --recursive --exclude [n-t]*', 'cp d s3://void --recursive --exclude ?ne.txt --exclude [!o]*',
              'mv d s3://void --recursive', 'cp missing s3://void --recursive', 'cp f.txt s3://void --recursive', 'cp s3://bkt out --recursive', 'cp s3://bkt/dir out --recursive', 'cp s3://bkt/dir . --recursive --page-size 1', 'cp s3://bkt/dir out --recursive --exclude *.html', 'cp s3://bkt/dir s3://void/n --recursive', 'mv s3://bkt/dir s3://void/n --recursive', 'mv s3://bkt/dir out --recursive', 'cp s3://bkt/dir s3://void --recursive --metadata a=b', 'cp s3://cold . --recursive', 'cp s3://cold s3://void --recursive', 'cp s3://void . --recursive', 'cp s3://none . --recursive',
              'rm s3://bkt/a.txt', 'rm s3://bkt/none', 'rm s3://bkt', 'rm s3://bkt --recursive', 'rm s3://bkt/dir --recursive', 'rm s3://bkt/dir --recursive --exclude *.html --include sub/*', 'rm s3://bkt --recursive --dryrun', 'rm s3://bkt/dir/ --recursive --quiet', 'rm f.txt', 'rm s3://bkt/a.txt --request-payer', 'rm s3://none --recursive', 'rm s3://bkt/dir --recursive --only-show-errors', 'rm s3://bkt/dir/', 'rm s3://bkt/dir --recursive --page-size 2'): yield c('s3 ' + x, LOCAL)
    for x in ('d s3://void', 'd s3://void --delete', 'dir s3://bkt/dir', 'dir s3://bkt/dir --delete', 'dir s3://bkt/dir --size-only', 'dir s3://bkt/dir --exact-timestamps', 's3://bkt/dir dir', 's3://bkt/dir dir --delete', 's3://bkt/dir dir --size-only', 's3://bkt/dir dir --exact-timestamps', 's3://bkt/dir dir --size-only --exact-timestamps', 's3://bkt/dir new/x', 's3://bkt/dir s3://other-bkt/dir', 's3://bkt/dir s3://other-bkt/dir --delete', 's3://bkt/dir dir --delete --exclude *.txt', 's3://bkt/dir dir --delete --dryrun', 'dir s3://bkt/dir --delete --exclude sub/*',
              's3://bkt/dir/ dir/ --page-size 2', 'missing s3://bkt', 's3://none dir', 's3://bkt--x-s3 dir', 'dir dir2', 's3://bkt/dir s3://none/dir', 'dir s3://none', 's3://cold/g out', 's3://bkt s3://bkt --delete', 'f.txt s3://void', 'dir s3://bkt/dir --recursive', 'dir s3://bkt/dir --acl private --storage-class GLACIER'): yield c('s3 sync ' + x, CLEAN + SAME)
    # Parts.
    for x in ('cp big.bin s3://void/', 'cp at s3://void/', 'cp under s3://void/', 'cp steps s3://void/', 'mv big.bin s3://void/', 'cp s3://meta/big o', 'cp s3://meta/two o', 'cp s3://meta . --recursive', 'cp . s3://void --recursive', 'sync . s3://void', 'mv s3://meta/big o', 'cp big.bin s3://void/ --dryrun', 'cp s3://meta/big s3://void/', 'cp s3://meta/big s3://void/ --copy-props none', 'cp s3://meta/big s3://void/ --copy-props metadata-directive', 'cp s3://meta/big s3://void/ --metadata-directive REPLACE --content-type q/r', 'mv s3://meta/big s3://void/', 'cp s3://meta s3://void --recursive', 'cp big.bin s3://void/ --sse aws:kms --acl private --metadata a=b --checksum-algorithm SHA256 --storage-class STANDARD_IA',
              'cp big.bin s3://void/ --sse-c AES256 --sse-c-key 0123456789abcdef0123456789abcdef --request-payer', 'cp s3://meta/big s3://void/ --request-payer --checksum-algorithm CRC32'):
        yield c('s3 ' + x, LARGE); yield c('s3 ' + x, LARGE + [SMALL])
    for m, p in (('PUT', '/void/big.bin?partNumber=2'), ('PUT', '/void/big.bin?uploadId=u1&partNumber=2'), ('POST', '/void/big.bin?uploads'), ('POST', '/void/big.bin?uploadId'), ('GET', '/meta/big')):
        yield c('s3 cp big.bin s3://void/', LARGE, faults={(m, p): deny}); yield c('s3 cp s3://meta/big o', LARGE, faults={(m, p): deny})
    # Settings.
    for t in (b'  multipart_threshold = x\n', b'  multipart_chunksize = 0\n', b'  max_concurrent_requests = -1\n', b'  max_concurrent_requests = two\n', b'  max_bandwidth = 1\n', b'  max_bandwidth = 10MB/s\n', b'  max_bandwidth = 80Mb/s\n', b'  max_bandwidth = 10MB\n', b'  target_bandwidth = x\n', b'  preferred_transfer_client = y\n', b'  preferred_transfer_client = classic\n', b'  multipart_threshold = 1GiB\n', b'  max_queue_size = 0\n', b'  payload_signing_enabled = true\n', b'  addressing_style = virtual\n', b'  addressing_style = path\n'):
        yield c('s3 cp f.txt s3://bkt/n', LOCAL + [CONF(t)])
    for e in ({'AWS_REQUEST_CHECKSUM_CALCULATION': 'when_required'}, {'AWS_RESPONSE_CHECKSUM_VALIDATION': 'when_required'}): yield c('s3 cp f.txt s3://bkt/n', LOCAL, e); yield c('s3 cp s3://bkt/a.txt o', LOCAL, e); yield c('s3 cp big.bin s3://bkt/n', LARGE, e)


ALL = []
SPEED = re.compile(rb'\([^()]*/s\)')

def tidy(many):
    def f(raw):
        """Without what depends on how fast it went, and in which order."""
        out = raw
        out = re.sub(rb'\.[0-9a-fA-F]{8}(?=\')', b'.TEMP', out)
        out = re.sub(rb' \(calculating\.\.\.\)|~', b'', SPEED.sub(b'(SPEED)', out))
        out = re.sub(rb' +([\r\n])', rb'\1', out)
        if len(out) > 1000000: return hashlib.sha256(raw).hexdigest().encode() + b' %d' % len(raw)
        if not many: return out
        return b'\n'.join(sorted(x for x in re.split(rb'[\r\n]', out) if not x.startswith(b'Completed ')))
    return f


def one(i):
    words, files, env, faults, seed = ALL[i]
    if not hasattr(one, 'stub'): one.stub = Stub()
    store = type('Own', (Store,), {'seed': seed, 'faults': faults})
    words = words + ['--endpoint-url', one.stub.url]
    many = words[1] in ('sync', 'rm', 'rb') or '--recursive' in words or files and files[0][0] == 'work/big.bin'
    wrong = [('harness', '', 'stuck')]
    for turn in range(4):
        try: wrong = compare(one.stub, words, store, True, env, files, ordered=False, times=True, tidy=tidy(many))
        except Stuck: continue
        except Exception: return words, faults, [('harness', '', traceback.format_exc())]
        if not wrong: break
    return words, faults, wrong


def main():
    q = argparse.ArgumentParser(); q.add_argument('--show', type=int, default=200); q.add_argument('only', nargs='?')
    a = q.parse_args()
    began = time.time()
    ALL.extend(j for j in cases() if not a.only or re.search(a.only, ' '.join(j[0])))
    create_clidriver([]); gc.freeze()
    with multiprocessing.Pool(1 if diff.MAC else 16, own_home) as pool: done = pool.map(one, diff.part(range(len(ALL))), chunksize=1)
    bad = [x for x in done if x[2]]
    for x in bad[:a.show]: print(told(1500, *x))
    print(f'{len(done)} commands, {len(done) - len(bad)} the same, {len(bad)} different in {time.time() - began:.0f} s')
    sys.exit(bool(bad))


if __name__ == '__main__': main()
