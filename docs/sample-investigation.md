# Worked investigation using public sources

Use a reserved example domain for a reproducible review. No outside credentials are necessary. The following steps use current provider responses, which may change or be unavailable.

1. Create an investigation called **Mail policy review** with the question “What mail handling policies are published for example.com?”
2. In **Collection**, select **Email security**, enter `example.com` and collect. Leave the DKIM selector blank unless you have a known selector. Read any provider errors before interpreting missing data.
3. Under **Assessments**, inspect MX, SPF and DMARC checks. Open each citation and compare the stored values with the generated statements. A null MX is a declaration that a domain does not accept mail. An SPF all mechanism concerns sender authorization. They answer different questions.
4. Collect the same domain with **Domain**. Check the duplicate count and any changed records. Verify the case in **Evidence vault**. In **Relationships**, filter to the domain and open one edge. In **Timeline**, compare the capture times.
5. If records support a conclusion, write a finding using the observed values and cite its actual evidence IDs. State uncertainty about implementation and delivery. No DNS query establishes that a given message passed authentication.
6. Download the PDF and CSV from **Reports** and compare their case ID and citations. Keep JSON for exact stored excerpts.

The original synthetic training fixture remains available to offline engine tests. Existing synthetic citations are retained and flagged. The application never inserts demonstration records during collection.
