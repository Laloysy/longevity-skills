# Regenerates tests/preventr_comparison.csv from tests/preventr_cases.csv.
# The cases are synthetic people, not real persons.
#
# Independent implementation: preventr 0.12.2 (CRAN, MIT licence),
# source tarball preventr_0.12.2.tar.gz sha256
# 6975313b1193e398f13c92863fd3c4f0418883d2772459de9d977bd57c0b5d63.
#
# Run from the skill directory:
#   Rscript tests/preventr_reference.R
#
# Two preventr outputs per case and horizon:
#   *_pr3: the public preventr::estimate_risk(), which rounds to 3 decimals;
#   *_prfull: preventr's own internal prep_terms()/run_models() with dp = 15,
#             i.e. the same coefficients and terms without rounding.
suppressPackageStartupMessages(library(preventr))
stopifnot(as.character(packageVersion("preventr")) == "0.12.2")

cases <- read.csv("tests/preventr_cases.csv", stringsAsFactors = FALSE)
outcomes <- c("total_cvd", "ascvd", "heart_failure")
rows <- list()
for (i in seq_len(nrow(cases))) {
  x <- cases[i, ]
  uacr <- if (is.na(x$uacr_mg_g)) NULL else x$uacr_mg_g
  model <- if (is.null(uacr)) "base" else "uacr"
  res <- estimate_risk(
    age = x$age, sex = x$sex, sbp = x$sbp, bp_tx = x$bp_tx == 1,
    total_c = x$total_c_mg_dl, hdl_c = x$hdl_c_mg_dl, statin = x$statin == 1,
    dm = x$dm == 1, smoking = x$smoking == 1, egfr = x$egfr, bmi = x$bmi,
    uacr = uacr, model = model, time = "both", chol_unit = "mg/dL", quiet = TRUE
  )
  stopifnot(identical(res$risk_est_10yr$model, model), identical(res$risk_est_30yr$model, model))
  dat <- data.frame(
    age = x$age, sbp = x$sbp, bp_tx = x$bp_tx, total_c = x$total_c_mg_dl,
    hdl_c = x$hdl_c_mg_dl, statin = x$statin, dm = x$dm, smoking = x$smoking,
    egfr = x$egfr, bmi = x$bmi
  )
  if (!is.null(uacr)) dat$uacr <- uacr
  terms <- preventr:::prep_terms(dat, model = model, units = "mg/dL")
  out <- list(case = x$case, model = model)
  for (years in c(10, 30)) {
    tag <- paste0(years, "yr")
    full <- preventr:::run_models(model, x$sex, tag, terms, dp = 15)
    for (o in outcomes) {
      out[[paste0("risk_", years, "y_", o, "_pr3")]] <- res[[paste0("risk_est_", tag)]][[o]]
      out[[paste0("risk_", years, "y_", o, "_prfull")]] <- full[[o]]
    }
  }
  rows[[i]] <- as.data.frame(out)
}
table <- merge(cases, do.call(rbind, rows), by = "case")
table <- table[order(table$case), ]
write.csv(table, "tests/preventr_comparison.csv", row.names = FALSE, na = "")
cat("wrote", nrow(table), "cases\n")
