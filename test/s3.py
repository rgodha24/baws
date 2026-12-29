"""`aws s3` against a store that remembers: what is printed, sent, and left on the disk.

    gen/py test/s3.py [--show N] [--client classic|default|asks|both|left] [REGEX]

The reference has two clients for transfers. `baws` asks what the `classic` one does and says what the one does that the reference picks by
itself. Told to be `classic` it is to do all of what that one does, requests too (`classic`); left alone, to print the same, end the same and
leave the same files and store (`default`), with the same requests as before or, where it fails, the first of them (`asks`). Where only the old client
does as `baws`, that is said and counts as the same. All of it takes about 200 s on 8 CPUs; `--client` or PART splits it.
`--client both` compares the reference with itself instead, one client against the other, and `left` the old one with `baws` left alone.
"""
import base64, email.utils, xml.sax.saxutils
import by_hand, collections, functools, hashlib
from by_hand import *
from awscrt import checksums as crt
import awscli.customizations.s3.factory as factory

# Whether another process holds the lock of the new client is chance here, and the old one is then taken instead.
factory.TransferManagerFactory._is_crt_client_running_in_other_aws_cli_process = lambda self: False

T0 = 1577836800
esc = lambda s: xml.sax.saxutils.escape(s)
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')


class Store:
    """Enough of S3: `seed` is {bucket: {key: (body, headers, time)}}, `faults` {(method, path start): answer}, None closing the connection."""
    seed, faults = {}, {}
    KEPT = re.compile(r'content-(type|language|disposition|encoding)|cache-control|expires|x-amz-(meta-.*|acl|grant-.*|storage-class|server-side-.*|website-.*|tagging|.*-directive|annotation.*)$')
    def __init__(self):
        self.buckets = {b: dict(o) for b, o in self.seed.items()}
        self.uploads, self.given, self.notes = {}, {}, {}
        self.made.append(self)
    def holds(self):
        """All there is in the end, with the headers that say something of the objects."""
        return {**{b: '' for b in self.buckets}, **{(b, k): (hashlib.sha256(v[0]).hexdigest()[:12], len(v[0]), self.given.get((b, k))) for b, o in self.buckets.items() for k, v in o.items()}, 'uploads': sorted(self.uploads), 'notes': self.notes}
    def keep(self, bucket, key, headers):
        kept = {k.lower(): v for k, v in headers.items() if self.KEPT.match(k.lower())}
        for k in ('x-amz-server-side-encryption-customer-key', 'x-amz-server-side-encryption-customer-key-md5'): kept.pop(k, None)
        said = ','.join(x for x in kept.pop('content-encoding', '').split(',') if x and x != 'aws-chunked')
        if said: kept['content-encoding'] = said
        self.given[bucket, key] = kept
    def plain(self, headers, body):
        """The body of a request that is sent in signed pieces."""
        if 'aws-chunked' not in (headers.get('Content-Encoding') or ''): return body
        out, at = b'', 0
        while True:
            end = body.index(b'\r\n', at); n = int(body[at:end].split(b';')[0], 16)
            if n == 0: return out
            out += body[end + 2:end + 2 + n]; at = end + n + 4
    def error(self, status, code, message='', more=''): return status, XML, f'<Error><Code>{code}</Code><Message>{message or code}</Message>{more}</Error>'.encode()
    def __call__(self, method, path, headers, body):
        host = headers.get('Host', '').split(':')[0]
        if host.endswith('.' + HOST): path = '/' + host[:-len(HOST) - 1] + path
        for (m, start), answer in self.faults.items():
            at, _, words = start.partition('?')
            if m == method and (path.startswith(start) or words and path.partition('?')[0] == at and set(words.split('&')) <= set(re.split('[?&]', path))): return answer
        p, _, q = path.partition('?')
        q = dict(urllib.parse.parse_qsl(q, keep_blank_values=True))
        bucket, _, key = urllib.parse.unquote(p[1:]).partition('/')
        if method in ('PUT', 'POST'): body = self.plain(headers, body)
        if not bucket: return self.list_buckets(q)
        if 'session' in q: return 200, XML, b'<CreateSessionResult><Credentials><SessionToken>st</SessionToken><SecretAccessKey>secret/key+1</SecretAccessKey><AccessKeyId>AKIAEXAMPLE</AccessKeyId><Expiration>2099-01-01T00:00:00Z</Expiration></Credentials></CreateSessionResult>'
        if method == 'PUT' and not key: self.buckets[bucket] = {}; self.notes[bucket] = body.decode(); return 200, {'Location': '/' + bucket}, b''
        if bucket not in self.buckets: return self.error(404, 'NoSuchBucket', 'The specified bucket does not exist', f'<BucketName>{bucket}</BucketName>') if method != 'HEAD' else (404, {}, b'')
        own = self.buckets[bucket]
        if not key:
            if method == 'DELETE': 
                if own: return self.error(409, 'BucketNotEmpty', 'The bucket you tried to delete is not empty')
                del self.buckets[bucket]; return 204, {}, b''
            return self.list(own, bucket, q)
        if 'annotation' in q: return self.annotation(own, bucket, key, q, headers, method, body)
        if method in ('GET', 'HEAD'): return self.get(own, key, q, headers, method)
        if method in ('PUT', 'POST') and headers.get('If-None-Match') == '*' and key in own: return self.error(412, 'PreconditionFailed', 'At least one of the pre-conditions you specified did not hold')
        if method == 'DELETE':
            if 'uploadId' in q: self.uploads.pop(q['uploadId'], None)
            else: own.pop(key, None)
            return 204, {}, b''
        if method == 'POST' and 'uploads' in q:
            name = 'u1' if key == 'big.bin' else 'u-' + hashlib.md5(key.encode()).hexdigest(); self.uploads[name] = {}; self.keep(bucket, key, headers)
            return 200, XML, f'<InitiateMultipartUploadResult><UploadId>{name}</UploadId></InitiateMultipartUploadResult>'.encode()
        if method == 'POST':
            own[key] = b''.join(v for _, v in sorted(self.uploads.pop(q['uploadId']).items())), {}, T0
            return 200, XML, b'<CompleteMultipartUploadResult><ETag>"m"</ETag></CompleteMultipartUploadResult>'
        if 'tagging' in q: self.notes[bucket, key] = body.decode(); return 200, {}, b''
        source = headers.get('x-amz-copy-source')
        if source:
            b, _, k = urllib.parse.unquote(source).lstrip('/').partition('/')
            if k not in self.buckets.get(b, {}): return self.error(404, 'NoSuchKey')
            data, had, _ = self.buckets[b][k]
            if headers.get('x-amz-copy-source-if-match') not in (None, had.get('Real', had.get('ETag', '"e"'))): return self.error(412, 'PreconditionFailed')
            if 'partNumber' in q:
                a, z = map(int, headers['x-amz-copy-source-range'][6:].split('-'))
                self.uploads[q['uploadId']][int(q['partNumber'])] = data[a:z + 1]
                return 200, XML, f'<CopyPartResult><ETag>"p{q["partNumber"]}"</ETag></CopyPartResult>'.encode()
            own[key] = data, had, T0; self.keep(bucket, key, headers)
            return 200, XML, b'<CopyObjectResult><ETag>"c"</ETag></CopyObjectResult>'
        if 'partNumber' in q:
            self.uploads[q['uploadId']][int(q['partNumber'])] = body
            return 200, {'ETag': f'"p{q["partNumber"]}"', 'x-amz-checksum-crc64nvme': headers.get('x-amz-checksum-crc64nvme') or 'x'}, b''
        own[key] = body, {}, T0; self.keep(bucket, key, headers)
        return 200, {'ETag': '"e"'}, b''
    def annotation(self, own, bucket, key, q, headers, method, body):
        if method == 'PUT':
            self.notes[bucket, key, q['annotationName']] = body.decode(), headers.get('x-amz-object-if-match'), q.get('versionId')
            return 200, XML, b'<PutObjectAnnotationResult/>'
        notes = own[key][1].get('Notes', {})
        if 'annotationName' in q: return 200, {'Content-Type': 'text/plain'}, notes[q['annotationName']]
        names = sorted(notes); at = int(q.get('continuation-token') or 0); more = f'<NextContinuationToken>{at + 2}</NextContinuationToken>' if at + 2 < len(names) else ''
        return 200, XML, f'<ListObjectAnnotationsResult><Annotations>{"".join(f"<Annotation><AnnotationName>{n}</AnnotationName></Annotation>" for n in names[at:at + 2])}</Annotations>{more}</ListObjectAnnotationsResult>'.encode()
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
            rows.append((k, f'<Contents><Key>{self.name(k, q)}</Key><LastModified>{iso(at)}</LastModified>{had.get("Listed", '<ETag>"e"</ETag>')}<Size>{len(data)}</Size><StorageClass>{had.get("x-amz-storage-class", "STANDARD")}</StorageClass></Contents>'))
        more = len(rows) > most; rows = rows[:most]
        token = f'<NextContinuationToken>{esc(rows[-1][0])}</NextContinuationToken>' if more else ''
        return 200, XML, f'<ListBucketResult><Name>{bucket}</Name><EncodingType>url</EncodingType><IsTruncated>{str(more).lower()}</IsTruncated>{token}{"".join(r for _, r in rows)}</ListBucketResult>'.encode()
    def name(self, k, q): return urllib.parse.quote(k, safe='/') if q.get('encoding-type') == 'url' else esc(k)
    def get(self, own, key, q, headers, method):
        if 'tagging' in q: return 200, XML, b'<Tagging><TagSet><Tag><Key>a b</Key><Value>c/d+</Value></Tag></TagSet></Tagging>'
        if key not in own: return (404, {}, b'') if method == 'HEAD' else self.error(404, 'NoSuchKey', 'The specified key does not exist.')
        data, had, at = own[key]
        real = had.get('Real', '"e"')  # An object that changed since it was looked at has another one.
        if headers.get('If-Match') not in (None, real): return self.error(412, 'PreconditionFailed', 'At least one of the pre-conditions you specified did not hold')
        had = {k: v for k, v in had.items() if k not in ('Notes', 'Listed', 'Real', 'Range') and not (k.startswith('x-amz-checksum') and (headers.get('Range') or not headers.get('x-amz-checksum-mode')))}
        out = {'ETag': '"e"', 'Last-Modified': email.utils.formatdate(at, usegmt=True), 'Content-Type': 'binary/octet-stream', 'Accept-Ranges': 'bytes', **had}
        if method == 'GET' and out['ETag']: out['ETag'] = real
        out = {k: v for k, v in out.items() if v is not None}
        if headers.get('Range'):
            a, z = headers['Range'][6:].split('-'); a = int(a); z = int(z) if z else len(data) - 1
            said = a == 0 and own[key][1].get('Range') or f'bytes {a}-{z}/{len(data)}'
            return 206, {**out, 'Content-Range': said}, data[a:z + 1]
        if method == 'HEAD': return 200, {**out, 'X-Length': str(len(data))}, data
        return 200, out, data


MB = 1024 * 1024
rng = random.Random(5)
BIG = rng.randbytes(9 * MB + 5)
O = lambda body, at=T0, **h: (body, {k.replace('_', '-'): v for k, v in h.items()}, at)
def sum_of(name, body):
    f, n = {'crc32': (crt.crc32, 4), 'crc32c': (crt.crc32c, 4), 'crc64nvme': (crt.crc64nvme, 8)}[name]
    return {'x_amz_checksum_type': 'FULL_OBJECT', 'x_amz_checksum_' + name: base64.b64encode(f(body).to_bytes(n, 'big')).decode()}
SEED = {'bkt': {'a.txt': O(b'hello'), 'dir/b.txt': O(b'bee', T0 + 100), 'dir/c.html': O(b'<p>'), 'dir/sub/d e+f%.bin': O(bytes(range(256)) * 8), 'dir/': O(b''), 'dir/é.json': O(b'{}'), 'empty': O(b''), 'x/../../up': O(b'up'), 'a.txt2': O(b'two')},
        'cold': {'g/ice': O(b'ice', x_amz_storage_class='GLACIER'), 'g/thawed': O(b'thaw', x_amz_storage_class='GLACIER', x_amz_restore='ongoing-request="false"'), 'g/warm': O(b'warm')},
        'meta': {'m': O(b'meta', Cache_Control='no-cache', Content_Language='en', x_amz_meta_a='1', Content_Type='text/x'), 'big': O(BIG, Content_Type='image/png', x_amz_meta_z='y', Content_Disposition='inline'), 'two': O(BIG[:8 * MB])},
        'caps': {'A.txt': O(b'big'), 'a.txt': O(b'small'), 'p/B': O(b'1'), 'p/b': O(b'2'), 'p/c': O(b'3')}, 'exp--x-s3': {'k/One': O(b'1'), 'k/one': O(b'2')},
        'large--x-s3': {'big': O(BIG)}, 'sums': {**{f'good-{n}': O(BIG, **sum_of(n, BIG)) for n in ('crc32', 'crc32c', 'crc64nvme')}, **{f'bad-{n}': O(BIG, **sum_of(n, b'x')) for n in ('crc32', 'crc32c', 'crc64nvme')}, 'small-bad': O(b'small', **sum_of('crc32', b'x')), 'small-good': O(b'small', **sum_of('crc64nvme', b'small')),
                 'parts': O(BIG, x_amz_checksum_type='COMPOSITE', x_amz_checksum_crc32='AAAAAA==-2'), 'sha': O(BIG, x_amz_checksum_type='FULL_OBJECT', x_amz_checksum_sha256='AAAA')},
        'odd': {'changed': O(BIG, Real='"f"'), 'range': O(BIG, Range=f'bytes 0-1/{len(BIG)}'), 'stars': O(BIG, Range='bytes 0-1/*'), 'untagged': O(BIG, ETag=None, Listed='', Real=None), 'small-untagged': O(b'x', ETag=None, Listed='', Real=None), 'small-changed': O(b'x', Real='"f"')},
        'noted': {'big': O(BIG, Notes={'a': b'one', 'b c': b'two', 'z': b'three'}), 'small': O(b's', Notes={'a': b'one'}), 'version': O(BIG, x_amz_version_id='v1', Notes={'n': b'x'}), 'none': O(BIG)},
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
    def c(line, files=(), env={}, faults={}, seed=SEED, region='us-east-1', only=''):
        return shlex.split(line) + (['--region', region] if region else []), list(files), env, faults, seed, only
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

    yield from newer(c, deny)


def newer(c, deny):
    """What came after 2.27.2."""
    failed = (412, XML, b'<Error><Code>PreconditionFailed</Code><Message>At least one of the pre-conditions you specified did not hold</Message></Error>')
    taken = CLEAN + SAME + [('work/a.txt', b'mine', T0)]
    # --no-overwrite
    for x in ('cp f.txt s3://bkt/a.txt', 'cp f.txt s3://bkt/new', 'mv f.txt s3://bkt/a.txt', 'mv f.txt s3://bkt/new', 'cp s3://bkt/a.txt a.txt', 'cp s3://bkt/a.txt new', 'cp s3://bkt/a.txt .', 'mv s3://bkt/a.txt a.txt', 'mv s3://bkt/a.txt new', 'cp s3://meta/m s3://bkt/a.txt', 'cp s3://meta/m s3://bkt/new', 'mv s3://meta/m s3://bkt/a.txt', 'mv s3://meta/m s3://bkt/new',
              'cp dir s3://bkt/dir --recursive', 'mv dir s3://bkt/dir --recursive', 'cp s3://bkt/dir dir --recursive', 'mv s3://bkt/dir dir --recursive', 'cp s3://bkt/dir s3://other-bkt/dir --recursive', 'mv s3://bkt/dir s3://other-bkt/dir --recursive', 'sync dir s3://bkt/dir', 'sync s3://bkt/dir dir', 'sync s3://bkt/dir s3://other-bkt/dir', 'sync s3://bkt/dir dir --delete', 'sync s3://bkt/dir dir --size-only', 'sync dir s3://bkt/dir --exact-timestamps --delete',
              'cp f.txt s3://bkt/a.txt --dryrun', 'cp s3://bkt/a.txt a.txt --dryrun', 'sync dir s3://bkt/dir --dryrun', 'cp f.txt s3://bkt/a.txt --quiet', 'cp f.txt s3://bkt/a.txt --only-show-errors', 'cp f.txt s3://bkt/a.txt --no-progress', 'cp s3://bkt/a.txt link', 'rm s3://bkt/a.txt'): yield c(f's3 {x} --no-overwrite', taken)
    for x in ('cp big.bin s3://bkt/a.txt', 'mv big.bin s3://bkt/a.txt', 'cp big.bin s3://bkt/new', 'cp s3://meta/big s3://bkt/a.txt', 'mv s3://meta/big s3://bkt/a.txt', 'cp s3://meta/big s3://bkt/new', 'cp s3://meta/big at', 'cp . s3://bkt --recursive'): yield c(f's3 {x} --no-overwrite', LARGE)
    for x, given in (('cp - s3://bkt/a.txt', b'in'), ('cp - s3://bkt/new', b'in'), ('cp - s3://bkt/a.txt', BIG), ('cp s3://bkt/a.txt -', b'')): yield c(f's3 {x} --no-overwrite', [('stdin', given)])
    yield c('s3 cp f.txt s3://bkt/a.txt', LOCAL, faults={('PUT', '/bkt'): failed}); yield c('s3 cp f.txt s3://bkt/a.txt --no-overwrite', LOCAL, faults={('PUT', '/bkt'): deny})
    # --case-conflict
    for how in ('ignore', 'skip', 'warn', 'error', 'x'):
        for x in ('cp s3://caps new --recursive', 'mv s3://caps new --recursive', 'sync s3://caps new', 'cp s3://caps . --recursive', 'sync s3://caps .', 'cp s3://caps/a.txt .', 'cp s3://caps new --recursive --dryrun', 'cp s3://caps new --recursive --exclude *p/B', 'cp s3://exp--x-s3/k new --recursive', 'cp f.txt s3://caps/', 'cp s3://caps s3://void --recursive', 'cp s3://caps new --recursive --quiet'):
            yield c(f's3 {x} --case-conflict {how}', [('work/A.txt', b'here', T0), ('work/p/b', b'2', T0 - 9), ('work/f.txt', b'f', T0)])
    # --tags
    for x in ('--tags a b', '--tags a b --tags c d', "--tags 'k e+y' 'v/a=l&é~'", '--tags a', '--tags a b c', "--tags '' ''", '--tags a 1 --tags a 2'):
        yield c(f's3 cp f.txt s3://bkt/n {x}', LOCAL); yield c(f's3 cp big.bin s3://bkt/n {x}', LARGE); yield c(f's3 mb s3://new {x}'); yield c(f's3 mb s3://new {x} --region eu-west-1', region=None)
    for x in ('mv f.txt s3://bkt/n', 'cp d s3://void --recursive', 'sync d s3://void', 'cp s3://bkt/a.txt o', 'cp s3://bkt/a.txt s3://bkt/b', 'rm s3://bkt/a.txt', 'sync s3://bkt s3://void', 'cp f.txt s3://bkt/n --dryrun'): yield c(f's3 {x} --tags a b', CLEAN)
    yield c('s3 cp - s3://bkt/in --tags a b', [('stdin', b'in')])
    # Buckets of an account.
    for x in ('mb s3://new-an', 'mb s3://new-an --tags a b', 'mb s3://new-an --region eu-west-1', 'mb s3://b-123456789012-us-east-1-an'): yield c('s3 ' + x)
    # Parts of an upload that isn't done.
    for x in ('--upload-id u --part-number 1', '--upload-id u', '--part-number 1', '--upload-id u/+ --part-number 10000 --expires-in 60', '--upload-id u --part-number x', "--upload-id '' --part-number 0", '--part-number 0'): yield c(f"s3 presign 's3://bkt/dir/é k' {x}")
    # --copy-props all
    for x in ('cp s3://noted/big s3://void/', 'mv s3://noted/big s3://void/', 'cp s3://noted/small s3://void/', 'cp s3://noted/version s3://void/', 'cp s3://noted/none s3://void/', 'cp s3://noted s3://void --recursive', 'sync s3://noted s3://void', 'cp s3://noted/big s3://void/ --request-payer', 'cp s3://meta/m s3://void/ --content-type a/b', 'cp f.txt s3://void/', 'cp s3://noted/big o'):
        for how in ('all', 'default', 'none', 'metadata-directive') if 'big s3' in x or 'small' in x else ('all',): yield c(f's3 {x} --copy-props {how}', LOCAL)
    yield c('s3 cp s3://noted/big s3://void/ --copy-props all --metadata-directive COPY'); yield c('s3 cp s3://noted/big s3://void/ --copy-props some')
    for m, p in (('PUT', '/void/big?annotation&annotationName=b'), ('PUT', '/void/big?annotation'), ('GET', '/noted/big?annotation&annotationName=z'), ('GET', '/noted/big?annotation'), ('GET', '/noted/big?tagging')):
        for v in ('cp', 'mv'): yield c(f's3 {v} s3://noted/big s3://void/ --copy-props all', faults={(m, p): deny})
    # How progress is shown.
    for x in ('--progress-frequency 0', '--progress-frequency 100', '--progress-multiline', '--progress-multiline --progress-frequency 100', '--progress-frequency x', '--progress-frequency -1', '--progress-multiline --no-progress', '--progress-multiline --quiet'):
        yield c(f's3 cp f.txt s3://bkt/n {x}', LOCAL); yield c(f's3 cp s3://bkt/a.txt o {x}', LOCAL); yield c(f's3 cp s3://bkt/dir o --recursive {x}', LOCAL); yield c(f's3 cp steps s3://bkt/n {x}', LARGE)
    # Links at the other end.
    ways = [('work/f.txt', b'file', T0), ('work/real/x', b'x', T0), ('work/ld', lambda p: os.symlink('real', p)), ('work/link', lambda p: os.symlink('f.txt', p)), ('work/t/k', b'k', T0), ('work/t/sub', lambda p: os.symlink('../real', p)), ('work/t/b.txt', lambda p: os.symlink('../f.txt', p)), ('work/lost', lambda p: os.symlink('nowhere', p))]
    for x in ('cp s3://bkt/a.txt link', 'cp s3://bkt/a.txt ld', 'cp s3://bkt/a.txt ld/', 'cp s3://bkt/a.txt ld/n', 'cp s3://bkt/a.txt lost', 'cp s3://bkt/dir ld --recursive', 'cp s3://bkt/dir t --recursive', 'mv s3://bkt/dir t --recursive', 'sync s3://bkt/dir t', 'sync s3://bkt/dir ld', 'sync s3://bkt/dir ld/more', 'cp s3://bkt/dir t --recursive --dryrun', 'cp s3://bkt/a.txt -', 'cp s3://bkt/a.txt real/../ld/n'):
        yield c(f's3 {x} --no-follow-symlinks', ways); yield c(f's3 {x}', ways)
    # Checksums.
    for n in ('SHA512', 'XXHASH64', 'XXHASH3', 'XXHASH128', 'CRC32C', 'SHA1', 'CRC64NVME', 'MD5'): yield c(f's3 cp f.txt s3://bkt/n --checksum-algorithm {n}', LOCAL); yield c(f's3 cp big.bin s3://bkt/n --checksum-algorithm {n}', LARGE); yield c(f's3 cp s3://meta/big s3://bkt/n --checksum-algorithm {n}'); yield c(f's3 cp s3://bkt/a.txt s3://bkt/n --checksum-algorithm {n}')
    for k in SEED['sums']:
        yield c(f's3 cp s3://sums/{k} o')
        if 'crc32' in k or 'small' in k: yield c(f's3 cp s3://sums/{k} -'); yield c(f's3 mv s3://sums/{k} o'); yield c(f's3 cp s3://sums/{k} o', env={'AWS_RESPONSE_CHECKSUM_VALIDATION': 'when_required'}); yield c(f's3 cp s3://sums/{k} o --checksum-mode ENABLED', env={'AWS_RESPONSE_CHECKSUM_VALIDATION': 'when_required'})
    yield c('s3 sync s3://sums new'); yield c('s3 cp s3://sums/bad-crc32 o --checksum-mode ENABLED')
    # Whether the new client looks for the checksum of what it streams.
    for k in ('sums/bad-crc32', 'sums/bad-crc64nvme', 'sums/good-crc32', 'sums/good-crc64nvme', 'sums/parts', 'sums/sha', 'sums/small-bad', 'odd/changed', 'odd/untagged', 'odd/small-changed', 'odd/small-untagged', 'bkt/a.txt'):
        x = f's3 cp s3://{k} -'
        # Without that it doesn't look at all, and so doesn't see that an object is another one by then.
        blind = 'classic' if k == 'odd/changed' else ''
        yield c(x); yield c(x + ' --checksum-mode ENABLED'); yield c(x + ' --checksum-mode ENABLED', env={'AWS_RESPONSE_CHECKSUM_VALIDATION': 'when_required'}); yield c(x, env={'AWS_RESPONSE_CHECKSUM_VALIDATION': 'when_required'}, only=blind)
        for t in (b'response_checksum_validation = when_required\ns3 =\n  multipart_threshold = 8MB\n', b's3 =\n  max_bandwidth = 100MB/s\n', b's3 =\n  preferred_transfer_client = classic\n', b's3 =\n  preferred_transfer_client = crt\n', b's3 =\n  multipart_chunksize = 5MB\n  max_concurrent_requests = 1\n'):
            yield c(x, [('.aws/config', b'[default]\n' + t, T0)], only=blind if b'when_required' in t else '')
    # Objects that change under way, and what is said of ranges.
    for k in SEED['odd']:
        for x in (f'cp s3://odd/{k} o', f'cp s3://odd/{k} -', f'mv s3://odd/{k} o', f'cp s3://odd/{k} s3://void/', f'mv s3://odd/{k} s3://void/'): yield c('s3 ' + x)
    yield c('s3 cp s3://odd s3://void --recursive'); yield c('s3 cp s3://odd/untagged s3://void/ --request-payer --sse-c-copy-source AES256 --sse-c-copy-source-key 0123456789abcdef0123456789abcdef'); yield c('s3 cp s3://bkt/a.txt o', faults={('GET', '/bkt/a.txt'): failed})
    # Keys of customers for the source.
    for x in ('cp s3://meta/big s3://void/', 'cp s3://meta s3://void --recursive', 'cp s3://meta/m s3://void/ --content-type a/b', 'cp s3://meta s3://void --recursive --content-type a/b'):
        yield c(f's3 {x} --sse-c AES256 --sse-c-key 0123456789abcdef0123456789abcdef'); yield c(f's3 {x} --sse-c-copy-source AES256 --sse-c-copy-source-key 0123456789abcdef0123456789abcdef --sse-c AES256 --sse-c-key x123456789abcdef0123456789abcdef')
    keyed = '--sse-c AES256 --sse-c-key 0123456789abcdef0123456789abcdef'
    for x in (f'cp s3://meta/big o {keyed}', f'cp s3://meta/big - {keyed}', f'cp s3://meta/big o {keyed} --request-payer --checksum-mode ENABLED', f'cp s3://meta/m o {keyed} --request-payer'): yield c('s3 ' + x)
    # Buckets that are asked with the keys of a session.
    for x in ('cp s3://large--x-s3/big o', 'cp s3://large--x-s3/big -', 'cp s3://large--x-s3 . --recursive', 'cp s3://large--x-s3/big s3://exp--x-s3/', 'rm s3://exp--x-s3/k --recursive', 'ls s3://exp--x-s3/k/', 'cp s3://exp--x-s3/k/one o --no-sign-request'): yield c('s3 ' + x)
    yield c('s3 cp big.bin s3://exp--x-s3/', LARGE); yield c('s3 cp f.txt s3://exp--x-s3/', LOCAL); yield c('s3 cp . s3://exp--x-s3/ --recursive', LARGE)
    # Onto itself.
    for x in ('s3://bkt/dir s3://bkt/dir/', 's3://bkt/dir/ s3://bkt/dir', 's3://bkt/dir/ s3://bkt/dir/', 's3://bkt s3://bkt/', 's3://bkt/dir s3://bkt/', 's3://bkt/dir// s3://bkt/dir/'): yield c(f's3 mv {x} --recursive'); yield c(f's3 mv {x}')
    # Settings.
    for t in (b'  io_chunksize = 1KB\n', b'  io_chunksize = 0\n', b'  io_chunksize = x\n', b'  should_stream = true\n', b'  should_stream = x\n', b'  direct_io = false\n', b'  disk_throughput = 10Gb/s\n', b'  disk_throughput = 1\n', b'  disk_throughput = x\n', b'  target_bandwidth = 1GB/s\n', b'  max_queue_size = 5\n', b'  max_bandwidth = 100MB/s\n',
              b'  max_bandwidth = 100MB/s\n  target_bandwidth = 1\n  io_chunksize = 9\n  max_queue_size = 5\n  should_stream = no\n  direct_io = no\n  disk_throughput = 1MB/s\n'):
        for w in (b'', b'  preferred_transfer_client = crt\n', b'  preferred_transfer_client = default\n'):
            yield c('s3 cp f.txt s3://bkt/n', LOCAL + [CONF(t + w)])
        yield c('s3 cp s3://bkt/a.txt s3://bkt/n', [CONF(t)]); yield c('s3 cp - s3://bkt/n', [('stdin', b'x'), CONF(t)])
    for t in (b'[default]\ns3 =\n', b'[default]\ns3 = x\n', b'[default]\ns3 = x\n[profile other]\n'):
        for x in ('s3 cp f.txt s3://bkt/n', 's3 cp a b', 's3 ls s3://bkt', 's3 presign s3://bkt/x', 's3api list-buckets', 'sts get-caller-identity'): yield c(x, LOCAL + [('.aws/config', t, T0)], faults={('POST', '/'): (200, XML, b'<R><GetCallerIdentityResult/></R>')})
    for t in (b'', b'  multipart_chunksize = 5GB\n', b'  multipart_chunksize = 5GB\n  preferred_transfer_client = crt\n', b'  multipart_chunksize = 1GB\n  max_queue_size = 1\n  should_stream = no\n', b'  multipart_chunksize = 1073741825\n  max_queue_size = 1\n  should_stream = no\n', b'  multipart_chunksize = 100TB\n', b'  multipart_threshold = 1\n', b'  multipart_threshold = 1\n  multipart_chunksize = 1\n'):
        for x in ('cp f.txt s3://bkt/n', 'cp s3://bkt/a.txt o', 'ls s3://bkt', 'cp s3://bkt/a.txt s3://bkt/n'): yield c('s3 ' + x, LOCAL + [CONF(t)])
    # The largest parts the new client can have, by what it aims for and by the memory it is given.
    steps = [(1, 1 << 27), (624999999, 1 << 27), (625000000, 1 << 28), (1249999999, 1 << 28), (1250000000, 1 << 30), (3124999999, 1 << 30), (3125000000, 1 << 31), (9374999999, 1 << 31), (9375000000, 1 << 32), (12499999999, 1 << 32), (12500000000, 5 << 30)]
    for gib, rate, size in [('', *x) for x in steps] + [('1', 1, 1 << 29), ('4', 1, 1 << 31), ('24', 1, 5 << 30), ('0', 1, 1 << 27)]:
        for n in (size, size + 1): yield c('s3 cp f.txt s3://bkt/n', LOCAL + [CONF(b'  multipart_chunksize = %d\n  target_bandwidth = %d\n  preferred_transfer_client = crt\n' % (n, rate))], env={'AWS_CRT_S3_MEMORY_LIMIT_IN_GIB': gib} if gib else {})
    for n in (1 << 27, (1 << 27) + 1, 1 << 30, (1 << 30) + 1):
        for w in (b'', b'  preferred_transfer_client = crt\n'): yield c('s3 cp f.txt s3://bkt/n', LOCAL + [CONF(b'  multipart_chunksize = %d\n  max_queue_size = 1\n  should_stream = no\n' % n + w)])
    for n in ('0', '5'): yield c(f's3 cp f.txt s3://bkt/n --cli-connect-timeout {n}', LOCAL); yield c(f's3 cp f.txt s3://bkt/n --cli-read-timeout {n}', LOCAL)
    for x in ('s3 cp f.txt s3://bkt/n', 's3 cp s3://bkt/a.txt o', 's3 cp nofile s3://bkt/n', 's3 cp a b', 's3 ls', 's3 rm s3://bkt/a.txt', 's3 mb s3://x', 's3 presign s3://a/b', 'dynamodb list-tables', 'dynamodb describe-table', 'dynamodb list-tables --max-items x',
              'dynamodb nope', 'dynamodb describe-table --generate-cli-skeleton', 'sts get-caller-identity', 'configure list', 's3api get-object --bucket b --key k o'):
        for n in ('--cli-connect-timeout -1', '--cli-read-timeout -1', '--cli-connect-timeout -2 --cli-read-timeout -3', '--cli-read-timeout -0'): yield c(f'{x} {n}', LOCAL)
    yield from broken(c)


def broken(c):
    """What goes wrong with a transfer, by what the service, the network and the disk say."""
    said = lambda code: b'<Error><Code>%s</Code><Message>m</Message></Error>' % code.encode()
    for code in ('SlowDown', 'InternalError', 'InternalErrors', 'RequestTimeout', 'RequestTimeTooSkewed', 'ServiceUnavailable', 'Throttling', 'ExpiredToken', 'NoSuchKey', 'PreconditionFailed'):
        for status in (400, 503): yield c('s3 cp f.txt s3://bkt/n', LOCAL, faults={('PUT', '/bkt/n'): (status, XML, said(code))})
        yield c('s3 cp big.bin s3://bkt/n', LARGE, faults={('POST', '/bkt/n?uploadId'): (200, XML, said(code))})
        for x in ('s3 cp s3://bkt/a.txt o', 's3 cp s3://bkt/a.txt -', 's3 cp s3://meta/big o'): yield c(x, faults={('GET', '/bkt/a.txt'): (400, XML, said(code)), ('GET', '/meta/big'): (400, XML, said(code))})
    for status in (301, 302, 307, 308, 400, 404, 405, 409, 412, 429, 500, 501, 502, 503, 504, 505, 520, 599):
        for body in (b'', said('Some')): yield c('s3 cp f.txt s3://bkt/n', LOCAL, faults={('PUT', '/bkt/n'): (status, XML, body)})
        yield c('s3 rm s3://bkt/a.txt', faults={('DELETE', '/bkt/a.txt'): (status, XML, b'')})
        for x in ('s3 cp s3://bkt/a.txt -', 's3 cp s3://bkt/a.txt o'): yield c(x, faults={('HEAD', '/bkt/a.txt'): (status, {}, b'')}); yield c(x, faults={('GET', '/bkt/a.txt'): (status, XML, said('Some'))})
        yield c('s3 cp big.bin s3://bkt/n', LARGE, faults={('POST', '/bkt/n?uploads'): (status, XML, said('Some'))})
        yield c('s3 mv s3://bkt/a.txt o', faults={('DELETE', '/bkt/a.txt'): (status, XML, said('Some'))})
        yield c('s3 cp s3://bkt/a.txt s3://bkt/n', faults={('PUT', '/bkt/n'): (status, XML, said('Some'))})
    yield c('s3 cp f.txt s3://bkt/n', LOCAL, faults={('PUT', '/bkt/n'): (301, XML, said('PermanentRedirect').replace(b'</Error>', b'<Endpoint>bkt.s3.eu-west-1.amazonaws.com</Endpoint></Error>'))})
    for url in ('http://127.0.0.1:1', 'http://nohost.invalid', 'https://127.0.0.1:1', 'http://nohost.invalid:81'):
        for x in ('cp f.txt s3://bkt/n', 'cp big.bin s3://bkt/n', 'mv f.txt s3://bkt/n', 'rm s3://bkt/n', 'rm s3://bkt/n --recursive', 'cp s3://bkt/a.txt o', 'cp s3://bkt/a.txt -', 'cp s3://bkt/a.txt s3://bkt/b', 'ls'):
            yield c(f's3 {x} --endpoint-url {url}', LARGE if 'big' in x else LOCAL)
    for x in ('cp f.txt s3://bkt/n', 'rm s3://bkt/n', 'cp s3://bkt/a.txt -', 'cp s3://bkt/a.txt o'): yield c(f's3 {x} --endpoint-url http://some.where', LOCAL, {'HTTP_PROXY': 'http://127.0.0.1:1'})
    for m, x in (('PUT', 'cp f.txt s3://bkt/n'), ('DELETE', 'rm s3://bkt/n'), ('HEAD', 'cp s3://bkt/a.txt -'), ('GET', 'cp s3://bkt/a.txt -'), ('GET', 'cp s3://bkt/a.txt o'), ('DELETE', 'mv s3://bkt/a.txt o')): yield c('s3 ' + x, LOCAL, faults={(m, '/bkt'): None})
    # Where a file can't be, and what isn't one.
    there = [('work/f.txt', b'f', T0), ('work/dir/a.txt/x', b'', T0), ('work/loop', lambda p: os.symlink('loop', p)), ('work/link', lambda p: os.symlink('f.txt', p)), ('work/lost', lambda p: os.symlink('nowhere', p)), ('work/pipe2', os.mkfifo)]
    # The old client waits for who reads a pipe.
    yield c('s3 cp s3://bkt/a.txt pipe2', there, only='default'); yield c('s3 mv s3://meta/big pipe2', there, only='default')
    for x in ('dir', 'dir/', 'loop', 'loop/x', 'L' * 245, 'L' * 250, 'L' * 255, 'L' * 300, 'é' * 120, 'é' * 127, '/dev/full', '/dev/null', '/proc/x', '/sys/x', 'link', 'lost', 'f.txt/x', 'f.txt/a/b', 'f.txt/a/b/c'):
        for v in ('cp', 'mv'): yield c(f's3 {v} s3://bkt/a.txt {x}', there)
        # How many parts the old client asked for before a file can't be had is chance.
        yield c(f's3 cp s3://meta/big {x}', there, only='default' if x in ('/proc/x', '/sys/x', 'f.txt/x', 'loop/x') or x[0] in 'Lé' else '')
    for x in ('cp s3://bkt/dir f.txt --recursive', 'sync s3://bkt/dir f.txt'): yield c(f's3 {x}', there)
    yield c('s3 cp s3://bkt/a.txt /dev/null', faults={('GET', '/bkt/a.txt'): (403, XML, said('AccessDenied'))})
    for x in ('rm s3://bkt/a.txt', 'sync s3://bkt/dir new', 'rb s3://bkt --force', 'cp missing s3://bkt', 'ls s3://bkt', 'cp f.txt s3://bkt/n --quiet', 'cp f.txt s3://bkt/n --dryrun'): yield c('s3 ' + x, LOCAL + [CONF(b'  max_bandwidth = 100MB/s\n  max_queue_size = 5\n')])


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


def quiet(out):
    """What is left when progress, which comes in other steps with each client, is taken away."""
    return b'\n'.join(x for x in tidy(True)(out).split(b'\n') if x) if len(out) < 1000000 else tidy(True)(out)


OF_REQUESTS = ('requests', 'method', 'path', 'headers', 'body', 'authorization')
REFERENCE, OURSELVES = diff.run_reference, diff.run_ours
# What runs first, with the setting, and then without it.
PAIRS = {'both': (REFERENCE, REFERENCE), 'left': (REFERENCE, OURSELVES), 'asks': (OURSELVES, OURSELVES)}
CHOICE = b'  preferred_transfer_client = classic\n'

def with_classic(files):
    """The files, with the setting that keeps the reference to its old client."""
    out, done = [], False
    for f in files:
        # What isn't a section of settings can't have one more.
        if f[0] == '.aws/config' and (b'preferred_transfer_client' in f[1] or f[1] == b'[default]\ns3 =\n' or b's3 = x' in f[1]): return files
        if f[0] == '.aws/config': f = (f[0], f[1] + CHOICE, *f[2:]); done = True
        out.append(f)
    return out if done else out + [CONF(CHOICE)]


def left_alone(run, words, env, home, cwd, stdin='/dev/null'):
    """Runs without the setting that the first run had."""
    path = os.path.join(home, '.aws/config'); had = open(path, 'rb').read(), os.stat(path).st_mtime
    open(path, 'wb').write(had[0].replace(b's3 =\n' + CHOICE, b'') if had[0].endswith(b's3 =\n' + CHOICE) else had[0].replace(CHOICE, b''))
    try: return run(words, env, home, cwd, stdin)
    finally: open(path, 'wb').write(had[0]); os.utime(path, (had[1], had[1]))


def looks_for_sum(words, files, env):
    """Whether only the new client asks for the checksum of an object that it looks at before it streams it."""
    settings = b''.join(f[1] for f in files if f[0] == '.aws/config')
    return (words[:2] == ['s3', 'cp'] and words[2].startswith('s3://') and words[3] == '-' and '--checksum-mode' not in words and env.get('AWS_RESPONSE_CHECKSUM_VALIDATION') != 'when_required'
            and not re.search(b'response_checksum_validation = when_required|client = (crt|default)|max_bandwidth', settings))


def other_asks(took, codes, looks):
    """What is asked with one client and not with the other; one that failed may have asked less. `looks` is the key whose checksum is asked for."""
    a, b = (diff.comparable(took[n]) for n in (1, 3))
    if looks:
        # That one header is what has to be more, in each such request.
        mode = [('x-amz-checksum-mode', 'ENABLED')]
        for n, (method, path, headers, body, auth) in enumerate(b):
            # A look at the bucket, to find its region, is not one.
            if method != 'HEAD' or not path.endswith('/' + looks): continue
            had = [h for h in headers if h[0].lower() == mode[0][0]]
            if had != mode: return [('requests', mode, had)]
            b[n] = method, path, [h for h in headers if h not in had], body, auth.replace(mode[0][0] + ';', '')
    a, b = (collections.Counter(map(repr, x)) for x in (a, b))
    more, less = list((b - a).elements()), list((a - b).elements())
    return [('requests', less, more)] if more or less and codes[1] == 0 else []


def one(job):
    i, client = job
    words, files, env, faults, seed, _ = ALL[i]
    if not hasattr(one, 'stub'): one.stub = Stub()
    if '--endpoint-url' not in words: words = words + ['--endpoint-url', one.stub.url]
    many = words[1:2] and words[1] in ('sync', 'rm', 'rb') or '--recursive' in words or files and files[0][0] == 'work/big.bin' or ' s3://' in ' '.join(words) and any('/big' in w or '/two' in w or '/odd/' in w or '/noted/' in w or '/sums/' in w for w in words)
    # What of small parts and of a folder that can't be made is told in time is chance.
    chance = any('f.txt/a/b' in w for w in words) or any(b'chunksize = 1\n' in f[1] for f in files if f[0] == '.aws/config')
    files = [(*f, T0) if len(f) == 2 and not callable(f[1]) else f for f in files]
    if client != 'default': files = with_classic(files)
    sent = client == 'classic' and not any(f[0] == '.aws/config' and b'client = crt' in f[1] for f in files)
    first, second = PAIRS.get(client, (REFERENCE, OURSELVES))
    ends = lambda run: lambda *a: (lambda r: codes.append(r[0]) or r)(run(*a))
    wrong = [('harness', '', 'stuck')]
    for turn in range(4):
        made, took, codes = [], [], []
        diff.run_reference, diff.run_ours = ends(first), ends(functools.partial(left_alone, second) if client in PAIRS else second)
        one.stub.take = lambda: took.append(Stub.take(one.stub)) or took[-1]
        store = type('Own', (Store,), {'seed': seed, 'faults': faults, 'made': made})
        try: wrong = compare(one.stub, words, store, True, env, files, ordered=False, times=True, tidy=quiet if client == 'both' or chance or many and not sent else tidy(many))
        except Stuck: continue
        except Exception: return [client] + words, faults, [('harness', '', traceback.format_exc())]
        if client == 'asks':
            wrong = other_asks(took, codes, words[2].split('/', 3)[-1] if looks_for_sum(words, ALL[i][1], env) else '')
            if not wrong: break
            continue
        if not sent: wrong = [w for w in wrong if w[0] not in OF_REQUESTS]
        a, b = made[0].holds(), made[-1].holds()
        if a != b: wrong.append(('store', {k: v for k, v in a.items() if k not in b or b[k] != v}, {k: v for k, v in b.items() if k not in a or a[k] != v}))
        if not wrong: break
        if client == 'default' and turn == 1 and not any(b's3 transfer client' in x for w in wrong for x in w[1:] if isinstance(x, bytes)):
            # Whether it is only that `baws` does as the old client, and that one something else than the new one.
            if not one((i, 'left'))[2] and one((i, 'both'))[2]: return ['as classic'] + words, faults, []
    return [client] + words, faults, wrong


def main():
    q = argparse.ArgumentParser(); q.add_argument('--show', type=int, default=200); q.add_argument('--client', choices=('classic', 'default', 'asks', 'both', 'left')); q.add_argument('only', nargs='?')
    a = q.parse_args()
    began = time.time()
    ALL.extend(j for j in cases() if not a.only or re.search(a.only, ' '.join(j[0])))
    jobs = [(i, w) for w in ([a.client] if a.client else ['classic', 'default', 'asks']) for i in range(len(ALL)) if ALL[i][5] in ('', w)]
    create_clidriver([]); gc.freeze()
    with multiprocessing.Pool(1 if diff.MAC else 16, own_home) as pool: done = pool.map(one, diff.part(jobs), chunksize=1)
    bad = [x for x in done if x[2]]
    for x in bad[:a.show]: print(told(1500, *x))
    for x in done:
        if x[0][0] == 'as classic': print('  only the old client does as baws:', ' '.join(x[0][1:x[0].index('--endpoint-url')]), *list(x[1])[:1])
    for w in dict.fromkeys(x[0][0] for x in done): n = [bool(x[2]) for x in done if x[0][0] == w]; print(f'{w}: {len(n) - sum(n)} of {len(n)} the same')
    print(f'{len(done)} commands, {len(done) - len(bad)} the same, {len(bad)} different in {time.time() - began:.0f} s')
    sys.exit(bool(bad))


if __name__ == '__main__': main()
