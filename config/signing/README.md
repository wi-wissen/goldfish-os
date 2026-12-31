# Keys of the image signature

Every image that is released is signed, and the devices install only what one of the keys in
this directory has signed. Two public keys belong here:

- `main.pub`: the key the release workflow signs with. Its private part is the secret
  `IMAGE_SIGNING_KEY` of the GitHub environment `signing`.
- `spare.pub`: a second key, whose private part is kept offline. If the first key is lost or
  has to be replaced, the devices accept images signed with this one without being installed
  again.

Make both with `build/image-signing.py new DIRECTORY` (a directory outside the repository)
and copy only the `.pub` files here. The image build stops while one of them is missing. More
public keys (`*.pub`) are accepted as well, for a change of keys. A private key never belongs
into the repository.
