# Permission request to Telex (draft)

Fill in the bracketed parts and send it from your university email address, which makes a reply more likely. Telex's store pages list its support contact; the store's policy pages are linked from https://www.telex.pk/agents.md.

---

**Subject:** Permission request: read-only product price data for a university data-engineering project

Dear Telex team,

I am [Your Name], a [degree/semester] student in [Department] at [University]. For my [course/final-year] project, supervised by [Supervisor Name], I am building a non-commercial price-comparison system. It records publicly listed prices of mobile phones, laptops, tablets and smart watches from Daraz and Telex once a day, so that shoppers can see price history and check whether discounts are genuine. Daraz has already given us permission to use its data for this project.

I would like to ask for your permission to collect product information from telex.pk in the same way. Specifically:

- **Data:** product name, brand, category, variant (RAM/storage), current price, list price, stock status and product URL. No customer, review or account data.
- **Volume:** one collection run per day, about [300–500] products, with at least 3 seconds between requests.
- **Method:** your public product feed or your UCP catalog API (`search_catalog`), with a clearly identified client: `PakEcomPriceResearch/1.0 (academic data-engineering project; non-commercial)`.
- **Use:** academic only. The data stays inside the project, is not resold or republished commercially, and every product links back to your store.

At the moment our identified client receives HTTP 429 ("local_rate_limited") on the product feed, and we do not want to get around this without your agreement. If you are willing, any of the following would help:

1. allow-listing our client or IP address [your IP, if static] for one daily run;
2. telling us the preferred method (for example, a hosted UCP agent profile or Web Bot Auth registration); or
3. providing a product/price export or feed.

I am happy to share the finished project with you and to stop collection at any time on request.

Thank you for considering this.

Kind regards,
[Your Name]
[University email] · [Phone]
[Supervisor Name], [Supervisor email]
