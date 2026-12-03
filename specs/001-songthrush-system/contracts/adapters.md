# Replaceable outside services

The only code that would change for a real provider. Chosen by a setting; only the offline
implementation is delivered.

## CardProvider (billing)

- `start(reference, amount_czk, language, return_url) -> (provider_ref, redirect_url)`
- `status(provider_ref) -> started | succeeded | failed | cancelled`

The service trusts `status`, never what the browser says on return. `FakeCardProvider` shows a page
marked as a test with Pay, Fail and Cancel. It asks for no card data and uses no network.

## EmailSender and SmsSender (messages)

- `EmailSender.send(key, to, subject, text, html)`
- `SmsSender.send(key, to, text)`

`key` identifies the message for ever; sending the same key again does nothing, on any day. File versions write
`outbox/email/<date>_<key>.eml` and `outbox/sms/<date>_<key>.txt`, by writing a temporary file and
renaming it. Before writing they look for any file ending in that key,
whatever its date. A failure raises an error that is stored on the message for the office.
