"""Verified extra exchange holidays for the performance and DCA views."""

# Verified exchange-wide closures missing from the normal XTAI calendar.
# Do not remove other dates merely because Yahoo is missing market-wide bars.
TW_SPECIAL_CLOSURES = {
    # Lekima and Mitag: verified against TWSE monthly trades and TPEx daily reports.
    "2019-08-09", "2019-09-30",
    # Khanun: TWSE press release 2023-08-02.
    "2023-08-03",
    # Gaemi: TAIFEX notice 8785; TWSE confirmed July 25 in its July 24 release.
    "2024-07-24", "2024-07-25",
    # Krathon: TAIFEX notice 8925 and TWSE closures confirmed in market notices.
    "2024-10-02", "2024-10-03",
    # Kong-rey: TWSE press release 2024-10-30.
    "2024-10-31",
    # Bavi: TAIFEX 2026-07-09 exchange notice; TWSE confirmed via its release.
    "2026-07-10",
}
