# SmartPrint

Print school notes from a phone while an old USB laser printer stays plugged into a Raspberry Pi. Pick individual pages from several PDFs, preview them in grayscale, add images and send one job to CUPS.

Built at home with a Raspberry Pi 5 and a Canon LBP2900B. The original setup printed real documents over Wi-Fi. This portable edition still needs a clean-device test.

```mermaid
flowchart LR
  A[Phone or laptop] -->|HTTP 8080| B[Web app]
  B -->|Selected pages| C[CUPS]
  D[Windows Ctrl+P] -->|Optional TCP 9100| E[Raw bridge]
  E --> C
  C -->|CAPT driver and USB| F[Canon printer]
  B --> G[(Local order history)]
```

## First run on a fresh Pi

Use Raspberry Pi OS based on Debian 13. Keep an existing installation in its own directory. Two servers cannot share the same port.

1. Configure a working local CUPS printer first. For the LBP2900B see the community [CAPT driver guide](https://github.com/mounaiban/captdriver/wiki). The driver is installed separately and retains its own licence. Run `lpstat -p` to find the queue name and `lp -d Canon2900 sample.pdf` with a real file to test it.
2. From the extracted project folder run `sh install.sh` as your regular user. It installs system packages via apt and prompts for a new founder password of at least 12 characters. It preserves existing credentials. requirements.txt lists Python dependencies for reference.
3. Edit `config.local` with `nano config.local`. Set PRINT_QUEUE to the exact queue name. Keep the default loopback address for local testing or set WEB_HOST to the Pi's Wi-Fi IPv4 address for family access. Find it with `hostname -I`. Save with Ctrl+O, Enter, Ctrl+X.
4. Run `sh start.sh`. Open `http://PI_ADDRESS:8080/` on the same trusted network. Replace PI_ADDRESS with the configured address. Try one page first. Use `/founder` for the private dashboard. Stop with Ctrl+C before enabling autostart.

The app creates web/treasury.sqlite3 on first launch. The installer creates web/founder_secret.json with a password hash and random signing key. Never copy another user's files. Keep config.local private and quote text containing spaces. Only use trusted configuration because the startup script reads it as shell code.

## Family and founder

The family page shows a playful ₹1,000 list price. Checkout defaults to free. Setting both UPI_ID and UPI_NAME in local configuration enables the QR screen after restart. The initial rate is ₹3 per printed page, adjustable in Treasury. A payment claim releases the print immediately. Verify receipts manually before marking them verified. No bank verification or enforced payment is included.

Founder orders are free. The dashboard shows order history and Pi health. Power controls are disabled by default and the example services prevent sudo elevation. Leave them disabled.

Limits include 50 MiB per web request, 20 documents and 50 output pages including copies. CUPS completion cannot confirm that paper came out. Check the tray before resending a job.

## Optional startup and Windows printing

For automatic startup edit services/smartprint-web.service to match your Linux username and project directory. Copy it with `sudo cp services/smartprint-web.service /etc/systemd/system/`, then run `sudo systemctl daemon-reload` and `sudo systemctl enable --now smartprint-web.service`. Inspect logs with `journalctl -u smartprint-web -n 30`.

For Windows Ctrl+P set RAW_HOST and RAW_CLIENT to the Pi and laptop IPv4 addresses respectively. Run `sh start.sh raw` separately. Use a Standard TCP/IP port on Windows with RAW port 9100 and a PostScript driver such as MS Publisher Imagesetter if available. The bridge passes data to lp. It bypasses web checkout. Large browser jobs can exceed its 100 MiB limit. Prefer the web upload for these. The raw service example follows the same installation steps as the web service.

## Troubleshooting

- Missing cups module? Use the system Python via start.sh and check python3-cups is installed.
- Queue idle? Check `lpstat -o` for pending work and `lpstat -W completed -o` for past jobs.
- Can't reach the page? Check the Pi address, Wi-Fi client isolation and whether another server already owns port 8080.

Read [SECURITY.md](SECURITY.md) before enabling network access.
