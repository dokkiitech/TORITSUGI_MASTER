type Json = Record<string, unknown>

const toBytes = (value: string) => {
  const base64 = value.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(value.length / 4) * 4, '=')
  return Uint8Array.from(atob(base64), (c) => c.charCodeAt(0))
}

const toText = (buffer: ArrayBuffer | null) => {
  if (!buffer) return undefined
  let binary = ''
  new Uint8Array(buffer).forEach((b) => { binary += String.fromCharCode(b) })
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

type ParsingCredential = typeof PublicKeyCredential & {
  parseRequestOptionsFromJSON?: (options: Json) => PublicKeyCredentialRequestOptions
  parseCreationOptionsFromJSON?: (options: Json) => PublicKeyCredentialCreationOptions
}

const parser = () => (typeof PublicKeyCredential === 'undefined' ? undefined : (PublicKeyCredential as ParsingCredential))

export const passkeysSupported = () => typeof PublicKeyCredential !== 'undefined' && !!navigator.credentials

function requestOptions(options: Json): PublicKeyCredentialRequestOptions {
  const native = parser()?.parseRequestOptionsFromJSON
  if (native) return native(options)
  const allow = (options.allowCredentials as Json[] | undefined) ?? []
  return {
    ...(options as object),
    challenge: toBytes(options.challenge as string),
    allowCredentials: allow.map((c) => ({ ...(c as object), id: toBytes(c.id as string) }) as unknown as PublicKeyCredentialDescriptor),
  } as unknown as PublicKeyCredentialRequestOptions
}

function creationOptions(options: Json): PublicKeyCredentialCreationOptions {
  const native = parser()?.parseCreationOptionsFromJSON
  if (native) return native(options)
  const user = options.user as Json
  const exclude = (options.excludeCredentials as Json[] | undefined) ?? []
  return {
    ...(options as object),
    challenge: toBytes(options.challenge as string),
    user: { ...(user as object), id: toBytes(user.id as string) },
    excludeCredentials: exclude.map((c) => ({ ...(c as object), id: toBytes(c.id as string) }) as unknown as PublicKeyCredentialDescriptor),
  } as unknown as PublicKeyCredentialCreationOptions
}

function serialize(credential: PublicKeyCredential): Json {
  const withJson = credential as PublicKeyCredential & { toJSON?: () => Json }
  if (withJson.toJSON) return withJson.toJSON()
  const body: Json = { clientDataJSON: toText(credential.response.clientDataJSON) }
  if (credential.response instanceof AuthenticatorAssertionResponse) {
    const assertion = credential.response
    Object.assign(body, {
      authenticatorData: toText(assertion.authenticatorData),
      signature: toText(assertion.signature),
      userHandle: toText(assertion.userHandle),
    })
  } else {
    const attestation = credential.response as AuthenticatorAttestationResponse
    Object.assign(body, { attestationObject: toText(attestation.attestationObject), transports: attestation.getTransports?.() ?? [] })
  }
  return {
    id: credential.id,
    rawId: toText(credential.rawId),
    type: credential.type,
    authenticatorAttachment: credential.authenticatorAttachment ?? undefined,
    clientExtensionResults: credential.getClientExtensionResults(),
    response: body,
  }
}

export async function getPasskey(options: Json) {
  const credential = await navigator.credentials.get({ publicKey: requestOptions(options) })
  if (!credential) throw new DOMException('No passkey', 'NotAllowedError')
  return serialize(credential as PublicKeyCredential)
}

export async function createPasskey(options: Json) {
  const credential = await navigator.credentials.create({ publicKey: creationOptions(options) })
  if (!credential) throw new DOMException('No passkey', 'NotAllowedError')
  return serialize(credential as PublicKeyCredential)
}
