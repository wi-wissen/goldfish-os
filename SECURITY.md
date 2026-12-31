# Security

## Report a vulnerability

Please report it privately through the [contact form](https://juliandorn.de/contact.php),
not as an issue or pull request. German and English are both fine. Useful are:

- what someone could do with it, and what they need for it (a place in the school's network,
  a session at the device, the device in their hands),
- the steps to reproduce it,
- the version of Goldfish OS (*Device Info*).

This is a small project without a bounty programme. You get an answer, and a note when the
fix is released.

## Supported versions

Only the newest version of each update channel gets fixes: *Stabil* and *Test*. Devices
install updates by themselves.

## Is it genuine?

The system images and the checksums of the installer sticks are signed with the project's key
([`config/signing/`](config/signing/README.md)). Devices refuse an image without this
signature. The [README](README.md#quick-start) shows how to check a stick you downloaded.
