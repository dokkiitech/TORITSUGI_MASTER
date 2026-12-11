from __future__ import annotations

import json
import time


class AuthError(Exception):
    def __init__(self, code, status=400, message=""):
        super().__init__(message or code)
        self.code, self.status, self.message = code, status, message or code


CODES = {
    "NotAuthorizedException": ("invalid_credentials", 401),
    "UserNotFoundException": ("invalid_credentials", 401),
    "CodeMismatchException": ("invalid_code", 400),
    "ExpiredCodeException": ("expired_code", 400),
    "InvalidPasswordException": ("weak_password", 400),
    "LimitExceededException": ("too_many_requests", 429),
    "TooManyRequestsException": ("too_many_requests", 429),
    "TooManyFailedAttemptsException": ("too_many_requests", 429),
    "WebAuthnNotEnabledException": ("passkeys_unavailable", 400),
    "WebAuthnChallengeNotFoundException": ("expired_challenge", 400),
    "WebAuthnCredentialNotSupportedException": ("passkey_not_supported", 400),
    "WebAuthnRelyingPartyMismatchException": ("passkey_wrong_site", 400),
    "WebAuthnOriginNotAllowedException": ("passkey_wrong_site", 400),
}


def tokens(result):
    auth = result["AuthenticationResult"]
    return {"access": auth["AccessToken"], "refresh": auth.get("RefreshToken"), "expires_in": auth.get("ExpiresIn", 3600)}


class CognitoAuth:
    def __init__(self, client_id, owner, client=None, cache_seconds=60):
        if client is None:
            import boto3
            client = boto3.client("cognito-idp")
        self.idp, self.client_id, self.owner = client, client_id, owner.lower()
        self.cache, self.cache_seconds = {}, cache_seconds

    def _call(self, name, **params):
        try:
            return getattr(self.idp, name)(**params)
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code")
            if code is None:
                raise
            mapped, status = CODES.get(code, ("auth_failed", 400))
            raise AuthError(mapped, status, getattr(exc, "response", {}).get("Error", {}).get("Message", "")) from exc

    def _challenge(self, result):
        if "AuthenticationResult" in result:
            return {"tokens": tokens(result)}
        return {"challenge": result["ChallengeName"], "session": result["Session"],
                "parameters": result.get("ChallengeParameters", {})}

    def sign_in(self, email, password):
        if email.lower() != self.owner:
            raise AuthError("invalid_credentials", 401)
        return self._challenge(self._call("initiate_auth", AuthFlow="USER_PASSWORD_AUTH", ClientId=self.client_id,
                                          AuthParameters={"USERNAME": email, "PASSWORD": password}))

    def new_password(self, session, password):
        return self._challenge(self._call("respond_to_auth_challenge", ClientId=self.client_id, Session=session,
                                          ChallengeName="NEW_PASSWORD_REQUIRED",
                                          ChallengeResponses={"USERNAME": self.owner, "NEW_PASSWORD": password}))

    def passkey_options(self):
        result = self._call("initiate_auth", AuthFlow="USER_AUTH", ClientId=self.client_id,
                            AuthParameters={"USERNAME": self.owner, "PREFERRED_CHALLENGE": "WEB_AUTHN"})
        if result.get("ChallengeName") != "WEB_AUTHN":
            raise AuthError("no_passkey", 400)
        return result["Session"], json.loads(result["ChallengeParameters"]["CREDENTIAL_REQUEST_OPTIONS"])

    def passkey_verify(self, session, credential):
        return self._challenge(self._call("respond_to_auth_challenge", ClientId=self.client_id, Session=session,
                                          ChallengeName="WEB_AUTHN",
                                          ChallengeResponses={"USERNAME": self.owner, "CREDENTIAL": json.dumps(credential)}))

    def refresh(self, refresh_token):
        result = self._call("initiate_auth", AuthFlow="REFRESH_TOKEN_AUTH", ClientId=self.client_id,
                            AuthParameters={"REFRESH_TOKEN": refresh_token})
        return tokens(result)

    def user(self, access, now=None):
        now = now or time.time()
        cached = self.cache.get(access)
        if cached and cached[1] > now:
            return cached[0]
        result = self._call("get_user", AccessToken=access)
        email = next((a["Value"] for a in result.get("UserAttributes", []) if a["Name"] == "email"), result.get("Username", ""))
        if email.lower() != self.owner:
            raise AuthError("not_owner", 403)
        self.cache = {k: v for k, v in self.cache.items() if v[1] > now}
        self.cache[access] = (email, now + self.cache_seconds)
        return email

    def forget(self, access):
        self.cache.pop(access, None)

    def sign_out(self, access):
        self.forget(access)
        self._call("global_sign_out", AccessToken=access)

    def forgot(self, email):
        if email.lower() != self.owner:
            return
        try:
            self._call("forgot_password", ClientId=self.client_id, Username=email)
        except AuthError as exc:
            if exc.code == "too_many_requests":
                raise

    def confirm_forgot(self, email, code, password):
        if email.lower() != self.owner:
            raise AuthError("invalid_code", 400)
        self._call("confirm_forgot_password", ClientId=self.client_id, Username=email,
                   ConfirmationCode=code, Password=password)

    def change_password(self, access, previous, proposed):
        self._call("change_password", AccessToken=access, PreviousPassword=previous, ProposedPassword=proposed)

    def start_registration(self, access):
        return self._call("start_web_authn_registration", AccessToken=access)["CredentialCreationOptions"]

    def complete_registration(self, access, credential):
        self._call("complete_web_authn_registration", AccessToken=access, Credential=credential)

    def passkeys(self, access):
        result = self._call("list_web_authn_credentials", AccessToken=access)
        return [{"id": c["CredentialId"], "name": c.get("FriendlyCredentialName") or c.get("AuthenticatorAttachment") or "Passkey",
                 "created_at": c["CreatedAt"].isoformat() if hasattr(c.get("CreatedAt"), "isoformat") else c.get("CreatedAt")}
                for c in result.get("Credentials", [])]

    def delete_passkey(self, access, credential_id):
        self._call("delete_web_authn_credential", AccessToken=access, CredentialId=credential_id)


class DevAuth:
    def __init__(self, owner="dev@localhost"):
        self.owner = owner

    def user(self, access, now=None):
        return self.owner
