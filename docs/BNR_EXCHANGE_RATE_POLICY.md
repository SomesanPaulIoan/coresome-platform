# BNR Exchange Rate Policy — Phase 5

## Official source

The BNR website states that, starting 6 August 2026, the XML daily exchange-rate
files are available only from the dedicated `curs.bnr.ro` subdomain. The
implemented source is therefore:

```text
https://curs.bnr.ro/nbrfxrates.xml
```

The XSD is published at `https://curs.bnr.ro/xsd/nbrfxrates.xsd`. The BNR
documents that the data are updated on banking days shortly after 13:00 and
recommends local caching to avoid excessive requests.

The implementation is in `commercial/bnr.py`. It accepts only HTTPS on exact
host `curs.bnr.ro`, uses TLS 1.2 or newer, validates XML content type, bounds
response size to 2 MiB, rejects `DOCTYPE`/`ENTITY` declarations, and parses the
document with Python's ElementTree without external entity resolution.

## Parsing and validation

The parser:

- requires the BNR `DataSet` root;
- reads dated `Cube` elements and the `Rate` with `currency="USD"`;
- supports an explicit BNR `multiplier` attribute;
- requires a finite positive rate in the accepted sanity range;
- stores the BNR publication date separately from the local retrieval time;
- stores a SHA-256 digest of the exact XML response;
- never derives a rate from another currency, a commercial bank quote, or a
  locally estimated value.

## Cache and freshness

Verified rows are stored in `bnr_exchange_rates`. A newly retrieved and valid
publication is reused for the configured refresh interval (six hours). If a
later refresh fails, Coresome may use the last verified official cache only
while its BNR publication date remains within the configured maximum age. The
default maximum is seven calendar days, which covers weekends and Romanian
public-holiday closures. A publication more than seven days behind the current
Europe/Bucharest date is rejected.

The service records the publication date, retrieval timestamp, source URL,
exact decimal rate, integer 1e-8 scaled value, and response digest. The first
production quote after activation will populate this cache. Until then,
Romanian quotes remain disabled because no verified rate exists.

## Immutable checkout snapshot

For a Romanian billing profile, checkout currency is RON. The requested USD
credit amount is converted with:

```text
RON minor units = round_half_up(USD credit minor units × BNR USD/RON rate)
```

The payment order stores the requested USD credits, the BNR decimal rate, its
publication date and retrieval time, the source URL, RON subtotal, tax snapshot,
and final RON payment total. A database trigger rejects changes to these quote
fields after the order is created. Later BNR publications cannot alter an
existing quote or payment order.

Customers outside Romania pay directly in USD. EUR is not introduced.

## Failure behavior

If the official source is unavailable and no valid cached publication can be
used, or if the cached publication is stale, the quote API returns
`503 BNR_RATE_UNAVAILABLE` and Romanian checkout creation is disabled. Coresome
does not display a guessed rate and does not apply a hidden currency markup.

## Operational monitoring

The private financial administration overview exposes recent BNR publications,
timestamps, rates, source URLs, and response hashes. An operator can verify
freshness without accessing provider or customer secrets. Automated alerts for
BNR source failure/staleness should be enabled with the remaining monitoring
configuration before live checkout activation.

## Verification evidence

Automated tests cover:

- exact Decimal parsing and rounding;
- malformed XML and entity rejection;
- weekend use of a published Friday cache;
- rejection of an unexpectedly stale cache;
- disabling checkout when BNR is unavailable without a valid cache;
- immutability of an already-created quote.

The official source URLs were checked on 2026-12-20 against the BNR relocation
notice and XML documentation. No BNR rate value was fabricated for tests;
automated tests use clearly synthetic rates.
