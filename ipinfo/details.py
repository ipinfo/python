"""
Details returned by the IPinfo service.
"""


class Details:
    """Encapsulates data for single IP address."""

    def __init__(self, details):
        """Initialize by settings `details` attribute."""
        self.details = details

    def __getattr__(self, attr):
        """Return attribute if it exists in details array, else return error."""
        # copy and pickle look up attributes before `details` is set
        details = self.__dict__.get("details", {})
        if attr not in details:
            raise AttributeError(f"{attr} is not a valid attribute of Details")

        return details[attr]

    @property
    def all(self):
        """Return all details as dict."""
        return self.details
