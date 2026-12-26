"""Exercise publication of a visible CLI change without GUI attachments."""

from test_publication import PublicationFixture


class CommandLinePublication(PublicationFixture):
    def record(self, key, kind, ok=True, **data):
        if kind == "verification":
            data.pop("comparison")
            data["app_checks"] = [dict(
                platform="cli", reason="Only the command prints the success message.", data="real",
                steps="Run the export command.", expected="Print the destination.",
                observed="The destination appeared on stdout.", evidence="export.log", verdict="pass",
            )]
        return super().record(key, kind, ok=ok, **data)

    def test_cli_change_needs_no_media_and_rejects_unapproved_attachments(self):
        head = self.perform(self.permit("commit", message="Print export destination"))["head"]
        self.perform(self.permit("fetch", source=self.source, head=head))
        self.perform(self.permit("push", head=head))
        self.permit("create", head=head, title="Export", media=self.media, body=self.body, ok=False)
        body = "Before export printed nothing. After export it prints the destination."
        receipt = self.perform(self.permit("create", head=head, title="Export", body=body))
        self.record("pr", "pr", **{k: receipt[k] for k in ("number", "base", "parent", "head", "tree")})
        view = self.cli("leader", "finish", self.run)
        self.assertEqual(view["tip"], head)
        self.assertEqual(view["comparisons"], {})
