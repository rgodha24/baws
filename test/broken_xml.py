"""Answers of broken XML: what expat says about them, and where.

    gen/py test/broken_xml.py [--show N] [REGEX]
"""
import by_hand
from by_hand import *

GOOD = '''<?xml version="1.0" encoding="UTF-8"?>
<GetUserResponse xmlns="https://iam.amazonaws.com/doc/2010-05-08/">
  <GetUserResult><!-- a note --><User><UserName>é &amp; b&#x41;&lt;</UserName><Path a="1" b='2 &quot;'>/</Path><Arn><![CDATA[a<b]]></Arn><Tags><member><Key>k</Key><Value/></member></Tags></User></GetUserResult>
  <ResponseMetadata><RequestId>r</RequestId></ResponseMetadata>
</GetUserResponse>
'''
SPLICE = ['<', '>', '&', '&foo;', '&#0;', '&#1;', '&#x1F;', '&#xD800;', '&#1114112;', '&#x;', '&#12', '&;', '& ', '"', "'", '=', '/', '\x01', '\x7f', '\x0b', '\ufffe', '\uffff', ']]>', ']]', '--', '<!--', '-->', '<!', '<!x', '<![', '<![CDATA[', '<?x y?>', '<?xml version="1.0"?>', '<? ?>',
          '<x:a/>', '<x:a xmlns:x="u"/>', '<b x:c="1"/>', '<b c="1" c="2"/>', '<b c="<"/>', "<b c='&foo;'/>", '<b c="&#1;"/>', '<b c/>', '<b c=d/>', '<b c="1"d="2"/>', '<b / >', '<1a/>', '<a b="1" >', '</>', '</ a>', '</User >', '<xml:a/>', '\r', '\r\n', '\t', ' ', '\n\n', 'é', '𝄞', '-', '.', ':', '1', 'x']
RAW = [b'\xff', b'\xc3', b'\xe2\x82', b'\xf0\x9d\x84', b'\xc0\x80', b'\xed\xa0\x80']
WHOLE = ['<', '<a', '<a>', '<a/', '<a/>x', '<a/><b/>', '</a>', 'text', ' ', '\n<?xml version="1.0"?><a/>', '<html><body><p>Bad gateway<br></body></html>', '<html><head><title>502 &nbsp;</title></head></html>', '<!DOCTYPE html>\n<html><body>x</body></html>', '<a></b>', '<a><b></a>', '<a>&amp', '<a>é', '<a>\né\n  é</b>', '{"a": 1}', '&amp;', '=', '1', '-', '<a/>\x01', '\x01', '<a/>&', '<?xml', '<a><![CDATA[x', '<a><![CDATA[x]]', '<a><!-- x', '<a>]]', '<a/> \n ', '<?xml?><a/>', '<?XML version="1.0"?><a/>', '<?xml version="1.0" standalone="yes" ?><a/>', '<?xml version="1.0" standalone="x"?><a/>', "<?xml version='1.0' encoding='latin1' standalone='no'?><a/>", '<?xml encoding="utf-8"?><a/>', '<?xml version="1.0" encoding="8"?><a/>', '<?xml version="1.0" a="b"?><a/>', '<?xml version = "1.0"?><a/>', '<?xml-x y?><a/>',
         '"abc"', '"abc"x', '"abc', "'a'>", 'a:b', '503 Slow', "can't", 'x&', '<a/>=', '<a/>"x"y', '<a>&a:b;</a>', '<a><![CDATA[x]', '<a><![CDATA[x]]]', '<a><![CDATA[]]', '<a b="&#1;"/>', '<a><c b="&foo;"/></a>', '<a:b/>', '<a::b/>', '<a:b:c/>', '<:a/>', '<a:/>', '<a xmlns:x=""/>', '\ufeff<a/>', '\ufeff<?xml version="1.0"?><a',
         '<!DOCTYPE html>', '<!DOCTYPE html><a>&nbsp;</a>', '<!DOCTYPE html PUBLIC "-//W3C//DTD HTML 4.01//EN" "http://www.w3.org/TR/html4/strict.dtd"><a>&nbsp;</a>', '<!DOCTYPE html PUBLIC "a" "b"><a b="&nbsp;"/>', '<!DOCTYPE HTML PUBLIC "-//IETF//DTD HTML 2.0//EN">\n<html><head>\n<title>503 Service Unavailable</title>\n</head></html>', '<!doctype html><a/>', '<!DOCTYPE><a/>', '<!---->x', '<a/><!DOCTYPE x>', '<!ELEMENT a>', '<!x>', '<![CDATA[x]]>',
         *(f'<?xml version="{v}"?><a/>' for v in ('1.1', '2.0', '1', '1.00', '1.x', ''))]

def cases():
    good, rng = GOOD.encode(), random.Random(int(os.environ.get('SEED', 1)))
    bodies = [w.encode() for w in WHOLE] + [good]
    # Each piece at some of the places where a character begins, and the document cut or missing something.
    for new in [s.encode() for s in SPLICE] + RAW:
        for _ in range(12): at = len(GOOD[:rng.randrange(len(GOOD) + 1)].encode()); bodies.append(good[:at] + new + good[at:])
    for _ in range(150): bodies.append(good[:rng.randrange(len(good))])
    for _ in range(150): at = rng.randrange(len(good)); bodies.append(good[:at] + good[at + rng.randrange(1, 9):])
    for i, b in enumerate(bodies): yield case('iam get-user' if i % 4 else 's3api get-bucket-location --bucket b', [(200, XML, b)] * 3, env={'AWS_MAX_ATTEMPTS': '1'})
    for status in (400, 403, 404, 500):
        for b in ('', '<a', '<Error><Code>AccessDenied</Code><Message>m</Message></Error>', '<html><br></html>'): yield case('s3api get-bucket-location --bucket b', [(status, XML, b.encode())] * 3); yield case('s3api get-bucket-acl --bucket b', [(status, XML, b.encode())] * 3)

if __name__ == '__main__': main(cases)
