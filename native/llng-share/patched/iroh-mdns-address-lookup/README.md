# iroh-mdns-address-lookup 0.6.1, modified for LLNG

Copy of the crate from crates.io (MIT OR Apache-2.0, n0 team,
https://github.com/n0-computer/iroh-address-lookups). One addition, marked `LLNG-641` in
`src/lib.rs`: the builder takes the IPv4 addresses of the network cards to use, because
swarm-discovery alone only uses the card of the default route. Drop this copy once the
published crate offers that.
