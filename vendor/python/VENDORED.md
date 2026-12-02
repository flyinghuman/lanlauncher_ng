# Bundled Python sources

- `ouisync/session`: upstream Ouisync session binding from `equalitie/ouisync`
  master commit `499fafe5f8b145fcf8c69dce8f672f5fe7a655b4`
  (`bindings/python/session/src/ouisync/session`), matching the bundled
  Ouisync CLI built from the same commit. The session protocol encodes request
  fields positionally, so binding and CLI must come from the same revision.
  Licensed under MPL-2.0; see `vendor/licenses/ouisync/MPL-2.0.txt`.
- `msgpack`: pure-Python implementation files from msgpack 1.1.2. Its C
  extension is omitted so the same bundle works on Windows and Linux; the
  upstream package automatically selects its fallback implementation.
  Licensed under Apache-2.0; see `vendor/licenses/msgpack/LICENSE.txt`.

The Ouisync session protocol uses MessagePack, which the Python standard
library does not implement. These sources are bundled so normal LLNG runtime
does not need Internet access or package installation.
