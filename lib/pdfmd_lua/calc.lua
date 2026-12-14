-- pdfmd: an inline calculator (v3.30.4). Inline code followed at once by a bare `{=}`
--
--   Two years, `2026 - 2006`{=}, give `2 * 20 / 10`{=} points.
--
-- is replaced by its value ("Two years, 20, give 4 points."). Only pure arithmetic is evaluated, by the small parser
-- below: nothing is run (no load, no R, no Python), so a document from anybody is safe. Code that is not followed by
-- `{=}`, and code blocks, are never touched. Anything the parser cannot evaluate (a name it does not know, a division
-- by zero, an unfinished expression) is kept as the code it was, with one WARN on stderr naming it.
--
-- Operators, loosest first:  + -   |   * /  % %% (remainder)  // %/% (floor division)   |   unary - +   |   ^ ** (right to left)
--   so -2^2 is -4 and 2^3^2 is 512, as in R, Python and Lua.   7 % 3 is 1, -7 % 3 is 2, 7 %/% 2 is 3.
-- |x| is the absolute value (|a - b| / c). A % that no operand follows is a percent sign, a label like a unit and not an
-- operator: 0.5 / 4 * 100% is 12.5, as in a lab report's "... * 100% = 12.5%". × · ÷ − (Unicode) are * * / -.
-- Numbers: 12, 0.5, .5, 6.022e23, 1e-3.   Constants: pi, deg (= pi/180, so sin(30*deg) is 0.5), Inf.
-- Functions (angles in radians; the d forms take degrees):
--   sin cos tan cot sec csc   asin acos atan acot (atan(y, x) is the two-argument arctangent)   sinh cosh tanh asinh acosh atanh
--   sind cosd tand asind acosd atand (degrees in / out)   exp ln log (log(x) is natural, log(x, base))   log10 log2 sqrt cbrt abs sign
--   floor ceil trunc round(x) round(x, digits) (half to even like R and Python: round(2.5) is 2; -M pdfmd-calc-round=away: 3)   min max (any number of arguments)
--   hypot(x, y)   factorial(n)
--   qnorm(p) pnorm(z)   qt(p, df) pt(t, df)  (lower tail, as in R; df may be a fraction or Inf; qt(0.975, 18) is 2.100922)
-- The result prints like R: up to 7 significant digits, 20 and not 20.0, no trailing zeros.
--
-- This filter is added only when a document has a `{=}` after inline code and `calc` is not off (pdfmd.py: calc_filter_args()).

-- Pandoc before 3.2 has no pandoc.Caption: a caption is the table {long, short}. This stands in (as in csv_table.lua).
if not pandoc.Caption then
  pandoc.Caption = function(long, short) return {long = long or {}, short = short} end
end
local EPS = 1e-15          -- a trig result this close to 0 is 0 (sin(pi) is 1.2e-16 in floating point)

local function fail(message) error({calc = message}, 0) end

local function finite(x)
  if x ~= x then fail("the result is not a number") end
  if x == math.huge or x == -math.huge then fail("the result is infinite") end
  return x
end

local function snap(x) return math.abs(x) < EPS and 0 or x end

local function argument(args, count, name)
  if #args ~= count then
    fail(string.format("%s takes %d argument%s", name, count, count == 1 and "" or "s"))
  end
  return args[1], args[2]
end

local function domain(ok, name) if not ok then fail(name .. " is not defined there") end end

local ROUND = "even"        -- "even" (R and Python: 2.5 is 2) or "away" (half away from zero: 2.5 is 3); -M pdfmd-calc-round

local function round(x, digits)
  digits = digits or 0
  if digits ~= math.floor(digits) or digits < 0 or digits > 15 then fail("round takes a whole number of digits from 0 to 15") end
  if ROUND == "even" then
    return tonumber(string.format("%." .. math.floor(digits) .. "f", x)) + 0.0    -- exact: 0.15 is 0.1499.. so 0.1, as in R and Python
  end
  local scale = 10 ^ digits
  local v = math.abs(x) * scale
  local lower = math.floor(v)
  local fraction = v - lower
  -- Scaling can put a decimal half just below .5 (1.005 * 100). Compare with the half in the original units;
  -- an exact integer has no half to correct, even when adding .5 would itself round back to that integer.
  if fraction >= 0.5 or (fraction > 0 and math.abs(x) == (lower + 0.5) / scale) then lower = lower + 1 end
  local r = lower / scale
  return x < 0 and -r or r
end

local function sign(x) return x > 0 and 1 or (x < 0 and -1 or 0) end

-- Statistics (v3.30.10): the normal and Student's t distributions, no libraries. Tested against R and SciPy: qnorm, pnorm about
-- 1e-15; qt about 1e-12 (3e-11 for p near 1e-12); pt about 1e-12 up to 1000 degrees of freedom, 1e-9 above.
local stats = {}

local LANCZOS = {0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059,
  12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7}

-- ln Gamma(x) for x > 0 (Lanczos, g = 7; relative error about 1e-15)
local function lgamma(x)
  if x < 0.5 then return math.log(math.pi / math.sin(math.pi * x)) - lgamma(1 - x) end
  x = x - 1
  local sum = LANCZOS[1]
  for i = 1, 8 do sum = sum + LANCZOS[i + 1] / (x + i) end
  local t = x + 7.5
  return 0.5 * math.log(2 * math.pi) + (x + 0.5) * math.log(t) - t + math.log(sum)
end

-- the continued fraction of the regularized incomplete beta function (modified Lentz)
local function beta_fraction(a, b, x)
  local tiny = 1e-300
  local qab, qap, qam = a + b, a + 1, a - 1
  local c, d = 1.0, 1 - qab * x / qap
  if math.abs(d) < tiny then d = tiny end
  d = 1 / d
  local h = d
  for m = 1, 1000 do
    local m2 = 2 * m
    local aa = m * (b - m) * x / ((qam + m2) * (a + m2))
    d = 1 + aa * d; if math.abs(d) < tiny then d = tiny end
    c = 1 + aa / c; if math.abs(c) < tiny then c = tiny end
    d = 1 / d; h = h * d * c
    aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
    d = 1 + aa * d; if math.abs(d) < tiny then d = tiny end
    c = 1 + aa / c; if math.abs(c) < tiny then c = tiny end
    d = 1 / d
    local delta = d * c
    h = h * delta
    if math.abs(delta - 1) < 1e-16 then break end
  end
  return h
end

-- I_x(a, b), the regularized incomplete beta function
local function ibeta(x, a, b)
  if x <= 0 then return 0.0 end
  if x >= 1 then return 1.0 end
  local front = math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * math.log(x) + b * math.log(1 - x))
  if x < (a + 1) / (a + b + 2) then return front * beta_fraction(a, b, x) / a end
  return 1 - front * beta_fraction(b, a, 1 - x) / b
end

-- Q(1/2, x), the regularized upper incomplete gamma function, for the normal tail: P(|Z| > z) = Q(1/2, z^2/2)
local function gamma_q_half(x)
  if x <= 0 then return 1.0 end
  local a = 0.5
  local front = math.exp(-x + a * math.log(x) - lgamma(a))
  if x < a + 1 then
    local sum, term, n = 1 / a, 1 / a, a
    for _ = 1, 1000 do
      n = n + 1; term = term * x / n; sum = sum + term
      if math.abs(term) < math.abs(sum) * 1e-17 then break end
    end
    return 1 - front * sum
  end
  local tiny = 1e-300
  local b = x + 1 - a
  local c, d = 1 / tiny, 1 / b
  local h = d
  for i = 1, 1000 do
    local an = -i * (i - a)
    b = b + 2
    d = an * d + b; if math.abs(d) < tiny then d = tiny end
    c = b + an / c; if math.abs(c) < tiny then c = tiny end
    d = 1 / d
    local delta = d * c
    h = h * delta
    if math.abs(delta - 1) < 1e-16 then break end
  end
  return front * h
end

-- the upper tail P(Z > z) for z >= 0
local function normal_tail(z) return 0.5 * gamma_q_half(z * z / 2) end

function stats.pnorm(z)
  if z ~= z then return z end
  if z == math.huge then return 1.0 elseif z == -math.huge then return 0.0 end
  if z >= 0 then return 1 - normal_tail(z) end
  return normal_tail(-z)
end

-- Wichura, AS 241 (PPND16): about 16 figures
function stats.qnorm(p)
  local q = p - 0.5
  local value
  if math.abs(q) <= 0.425 then
    local r = 0.180625 - q * q
    value = q * (((((((2.5090809287301226727e+3 * r + 3.3430575583588128105e+4) * r + 6.7265770927008700853e+4) * r
      + 4.5921953931549871457e+4) * r + 1.3731693765509461125e+4) * r + 1.9715909503065514427e+3) * r
      + 1.3314166789178437745e+2) * r + 3.3871328727963666080) /
      (((((((5.2264952788528545610e+3 * r + 2.8729085735721942674e+4) * r + 3.9307895800092710610e+4) * r
      + 2.1213794301586595867e+4) * r + 5.3941960214247511077e+3) * r + 6.8718700749205790830e+2) * r
      + 4.2313330701600911252e+1) * r + 1.0)
    return value
  end
  local r = q < 0 and p or 1 - p
  r = math.sqrt(-math.log(r))
  if r <= 5 then
    r = r - 1.6
    value = (((((((7.74545014278341407640e-4 * r + 2.27238449892691845833e-2) * r + 2.41780725177450611770e-1) * r
      + 1.27045825245236838258) * r + 3.64784832476320460504) * r + 5.76949722146069140550) * r
      + 4.63033784615654529590) * r + 1.42343711074968357734) /
      (((((((1.05075007164441684324e-9 * r + 5.47593808499534494600e-4) * r + 1.51986665636164571966e-2) * r
      + 1.48103976427480074590e-1) * r + 6.89767334985100004550e-1) * r + 1.67638483018380384940) * r
      + 2.05319162663775882187) * r + 1.0)
  else
    r = r - 5
    value = (((((((2.01033439929228813265e-7 * r + 2.71155556874348757815e-5) * r + 1.24266094738807843860e-3) * r
      + 2.65321895265761230930e-2) * r + 2.96560571828504891230e-1) * r + 1.78482653991729133580) * r
      + 5.46378491116411436990) * r + 6.65790464350110377720) /
      (((((((2.04426310338993978564e-15 * r + 1.42151175831644588870e-7) * r + 1.84631831751005468180e-5) * r
      + 7.86869131145613259100e-4) * r + 1.48753612908506148525e-2) * r + 1.36929880922735805310e-1) * r
      + 5.99832206555887937690e-1) * r + 1.0)
  end
  return q < 0 and -value or value
end

local LARGE_DF = 1000

-- P(T > t) for t >= 0
local function t_tail(t, df)
  if df == math.huge then return normal_tail(t) end
  if df > 1e6 then return normal_tail(t - t * (t * t + 1) / (4 * df)) end     -- the incomplete beta loses figures here
  return 0.5 * ibeta(df / (df + t * t), df / 2, 0.5)
end

function stats.pt(t, df)
  if t ~= t then return t end
  if t == math.huge then return 1.0 elseif t == -math.huge then return 0.0 end
  if t >= 0 then return 1 - t_tail(t, df) end
  return t_tail(-t, df)
end

-- Student's t quantile, lower tail
function stats.qt(p, df)
  if p == 0.5 then return 0.0 end
  local upper = p > 0.5
  local q = upper and 1 - p or p                      -- the tail that is solved for, 0 < q < 0.5
  local value
  if df == math.huge then
    value = -stats.qnorm(q)
  elseif df == 1 then
    value = 1 / math.tan(math.pi * q)
  elseif df == 2 then
    value = (1 - 2 * q) / math.sqrt(2 * q * (1 - q))
  elseif df > LARGE_DF then                           -- Cornish-Fisher (Abramowitz and Stegun 26.7.5)
    local z = -stats.qnorm(q)
    local z2 = z * z
    local g1 = z * (z2 + 1) / 4
    local g2 = z * (5 * z2 * z2 + 16 * z2 + 3) / 96
    local g3 = z * (3 * z2 * z2 * z2 + 19 * z2 * z2 + 17 * z2 - 15) / 384
    local g4 = z * (79 * z2 ^ 4 + 776 * z2 ^ 3 + 1482 * z2 ^ 2 - 1920 * z2 - 945) / 92160
    value = z + g1 / df + g2 / df ^ 2 + g3 / df ^ 3 + g4 / df ^ 4
  else
    local lo, hi = 0.0, 1.0
    while t_tail(hi, df) > q do lo = hi; hi = hi * 2; if hi > 1e300 then break end end
    for _ = 1, 300 do
      local mid = (lo + hi) / 2
      if t_tail(mid, df) > q then lo = mid else hi = mid end
      if hi - lo <= 1e-16 * hi then break end
    end
    value = (lo + hi) / 2
  end
  return upper and value or -value
end


function stats.mean(args, name)
  if #args == 0 then fail(name .. " needs a number") end
  local total = 0.0; for i = 1, #args do total = total + args[i] end
  return total / #args
end

function stats.ss(args, name)
  local m, total = stats.mean(args, name), 0.0
  for i = 1, #args do total = total + (args[i] - m) ^ 2 end
  return total
end

-- the sample variance (n - 1), from the deviations about the mean
function stats.variance(args, name)
  if #args < 2 then fail(name .. " needs at least two numbers") end
  return stats.ss(args, name) / (#args - 1)
end

-- Functions a document may also use as a variable name (`mean = 2.5` and `mean(a, b)` side by side): the names a
-- statistics function takes are ones a calculation is likely to have already (3.30.20); the older functions stay reserved.
local SOFT = {sum = true, mean = true, median = true, var = true, stdev = true, sd = true, sem = true, rsd = true,
  ci = true, gstat = true, gcrit = true, ss = true}

local FUNCTIONS = {
  sin = function(args) return snap(math.sin((argument(args, 1, "sin")))) end,
  cos = function(args) return snap(math.cos((argument(args, 1, "cos")))) end,
  tan = function(args) return snap(math.tan((argument(args, 1, "tan")))) end,
  cot = function(args)
    local x = argument(args, 1, "cot"); domain(math.tan(x) ~= 0 and math.abs(math.tan(x)) > EPS, "cot"); return 1 / math.tan(x)
  end,
  sec = function(args)
    local x = argument(args, 1, "sec"); domain(math.abs(math.cos(x)) > EPS, "sec"); return 1 / math.cos(x)
  end,
  csc = function(args)
    local x = argument(args, 1, "csc"); domain(math.abs(math.sin(x)) > EPS, "csc"); return 1 / math.sin(x)
  end,
  asin = function(args) local x = argument(args, 1, "asin"); domain(math.abs(x) <= 1, "asin"); return math.asin(x) end,
  acos = function(args) local x = argument(args, 1, "acos"); domain(math.abs(x) <= 1, "acos"); return math.acos(x) end,
  atan = function(args)
    if #args == 2 then return math.atan(args[1], args[2]) end
    return math.atan((argument(args, 1, "atan")))
  end,
  acot = function(args)
    local x = argument(args, 1, "acot"); return x == 0 and math.pi / 2 or math.atan(1 / x) + (x < 0 and math.pi or 0)
  end,
  sinh = function(args) local x = argument(args, 1, "sinh"); return (math.exp(x) - math.exp(-x)) / 2 end,
  cosh = function(args) local x = argument(args, 1, "cosh"); return (math.exp(x) + math.exp(-x)) / 2 end,
  tanh = function(args)
    local x = argument(args, 1, "tanh"); if x > 20 then return 1 elseif x < -20 then return -1 end
    local a, b = math.exp(x), math.exp(-x); return (a - b) / (a + b)
  end,
  asinh = function(args) local x = argument(args, 1, "asinh"); return math.log(x + math.sqrt(x * x + 1)) end,
  acosh = function(args) local x = argument(args, 1, "acosh"); domain(x >= 1, "acosh"); return math.log(x + math.sqrt(x * x - 1)) end,
  atanh = function(args) local x = argument(args, 1, "atanh"); domain(math.abs(x) < 1, "atanh"); return 0.5 * math.log((1 + x) / (1 - x)) end,
  sind = function(args) return snap(math.sin(math.rad((argument(args, 1, "sind"))))) end,
  cosd = function(args) return snap(math.cos(math.rad((argument(args, 1, "cosd"))))) end,
  tand = function(args)
    local x = argument(args, 1, "tand"); domain(math.abs(math.cos(math.rad(x))) > EPS, "tand"); return snap(math.tan(math.rad(x)))
  end,
  asind = function(args) local x = argument(args, 1, "asind"); domain(math.abs(x) <= 1, "asind"); return math.deg(math.asin(x)) end,
  acosd = function(args) local x = argument(args, 1, "acosd"); domain(math.abs(x) <= 1, "acosd"); return math.deg(math.acos(x)) end,
  atand = function(args)
    if #args == 2 then return math.deg(math.atan(args[1], args[2])) end
    return math.deg(math.atan((argument(args, 1, "atand"))))
  end,
  exp = function(args) return math.exp((argument(args, 1, "exp"))) end,
  ln = function(args) local x = argument(args, 1, "ln"); domain(x > 0, "ln"); return math.log(x) end,
  log = function(args)
    if #args == 2 then
      domain(args[1] > 0 and args[2] > 0 and args[2] ~= 1, "log"); return math.log(args[1]) / math.log(args[2])
    end
    local x = argument(args, 1, "log"); domain(x > 0, "log"); return math.log(x)
  end,
  log10 = function(args) local x = argument(args, 1, "log10"); domain(x > 0, "log10"); return math.log(x, 10) end,
  log2 = function(args) local x = argument(args, 1, "log2"); domain(x > 0, "log2"); return math.log(x, 2) end,
  sqrt = function(args) local x = argument(args, 1, "sqrt"); domain(x >= 0, "sqrt"); return math.sqrt(x) end,
  cbrt = function(args) local x = argument(args, 1, "cbrt"); return x < 0 and -((-x) ^ (1 / 3)) or x ^ (1 / 3) end,
  abs = function(args) return math.abs((argument(args, 1, "abs"))) end,
  sign = function(args) return sign((argument(args, 1, "sign"))) end,
  floor = function(args) return math.floor((argument(args, 1, "floor"))) + 0.0 end,
  ceil = function(args) return math.ceil((argument(args, 1, "ceil"))) + 0.0 end,
  trunc = function(args) local x = argument(args, 1, "trunc"); return (x < 0 and math.ceil(x) or math.floor(x)) + 0.0 end,
  round = function(args)
    if #args == 2 then return round(args[1], args[2]) end
    return round((argument(args, 1, "round")))
  end,
  min = function(args)
    if #args == 0 then fail("min needs a number") end
    local m = args[1]; for i = 2, #args do if args[i] < m then m = args[i] end end; return m
  end,
  max = function(args)
    if #args == 0 then fail("max needs a number") end
    local m = args[1]; for i = 2, #args do if args[i] > m then m = args[i] end end; return m
  end,
  hypot = function(args) local x, y = argument(args, 2, "hypot"); return math.sqrt(x * x + y * y) end,
  sum = function(args)
    if #args == 0 then fail("sum needs a number") end
    local total = 0.0; for i = 1, #args do total = total + args[i] end; return total
  end,
  mean = function(args) return stats.mean(args, "mean") end,
  ss = function(args) return stats.ss(args, "ss") end,
  median = function(args)
    if #args == 0 then fail("median needs a number") end
    local sorted = {}; for i = 1, #args do sorted[i] = args[i] end
    table.sort(sorted)
    local middle = (#sorted + 1) // 2
    return #sorted % 2 == 1 and sorted[middle] or (sorted[middle] + sorted[middle + 1]) / 2
  end,
  var = function(args) return stats.variance(args, "var") end,
  stdev = function(args) return math.sqrt(stats.variance(args, "stdev")) end,
  sd = function(args) return math.sqrt(stats.variance(args, "sd")) end,
  sem = function(args) return math.sqrt(stats.variance(args, "sem") / #args) end,
  rsd = function(args)
    local m = stats.mean(args, "rsd")
    if m == 0 then fail("rsd is not defined there (the mean is 0)") end
    return math.sqrt(stats.variance(args, "rsd")) / math.abs(m) * 100
  end,
  ci = function(args)                                    -- ci(0.95, x1, x2, ...): the half-width t * s / sqrt(n)
    local confidence = args[1]
    if confidence == nil or not (confidence > 0 and confidence < 1) then
      fail("ci takes the confidence first, a fraction such as 0.95, then the numbers")
    end
    local data = {}; for i = 2, #args do data[#data + 1] = args[i] end
    if #data < 2 then fail("ci needs at least two numbers after the confidence") end
    return stats.qt(1 - (1 - confidence) / 2, #data - 1) * math.sqrt(stats.variance(data, "ci") / #data)
  end,
  gstat = function(args)                                 -- Grubbs' G of the data: the largest |x - mean| / s
    if #args < 3 then fail("gstat needs at least three numbers") end
    local m, s, far = stats.mean(args, "gstat"), math.sqrt(stats.variance(args, "gstat")), 0
    if s == 0 then fail("gstat is not defined there (all the numbers are equal)") end
    for i = 1, #args do far = math.max(far, math.abs(args[i] - m)) end
    return far / s
  end,
  gcrit = function(args)                                 -- gcrit(n, alpha): the two-sided critical value of Grubbs' G
    local n, alpha = argument(args, 2, "gcrit")
    if n ~= math.floor(n) or n < 3 then fail("gcrit takes a whole number of observations, 3 or more") end
    if not (alpha > 0 and alpha < 1) then fail("gcrit takes a significance level between 0 and 1, such as 0.05") end
    local t = stats.qt(1 - alpha / (2 * n), n - 2)
    return (n - 1) / math.sqrt(n) * math.sqrt(t * t / (n - 2 + t * t))
  end,
  qnorm = function(args)
    local p = argument(args, 1, "qnorm")
    if not (p > 0 and p < 1) then fail("qnorm takes a probability between 0 and 1, not including them") end
    return stats.qnorm(p)
  end,
  pnorm = function(args) return stats.pnorm((argument(args, 1, "pnorm"))) end,
  qt = function(args)
    local p, df = argument(args, 2, "qt")
    if not (p > 0 and p < 1) then fail("qt takes a probability between 0 and 1, not including them") end
    if not (df > 0) then fail("qt takes degrees of freedom above 0 (or Inf)") end
    return stats.qt(p, df)
  end,
  pt = function(args)
    local t, df = argument(args, 2, "pt")
    if not (df > 0) then fail("pt takes degrees of freedom above 0 (or Inf)") end
    return stats.pt(t, df)
  end,
  factorial = function(args)
    local n = argument(args, 1, "factorial")
    if n ~= math.floor(n) or n < 0 or n > 170 then fail("factorial takes a whole number from 0 to 170") end
    local f = 1.0; for i = 2, n do f = f * i end; return f
  end,
}

local CONSTANTS = {pi = math.pi, deg = math.pi / 180, Inf = math.huge}

-- tokens: {kind = "num"|"name"|"op"|"end", value = ..., from = first byte, to = last byte}
local UNICODE_OPERATORS = {["\u{2212}"] = "-", ["\u{00D7}"] = "*", ["\u{00B7}"] = "*", ["\u{22C5}"] = "*", ["\u{00F7}"] = "/"}

local function tokenize(text)
  local tokens, i, n = {}, 1, #text
  local function add(kind, value, from, to) tokens[#tokens + 1] = {kind = kind, value = value, from = from, to = to} end
  while i <= n do
    local c = text:sub(i, i)
    local unicode                                              -- first: the locale's %a may take the lead byte of × for a letter
    if c:byte() >= 0x80 then
      for symbol, operator in pairs(UNICODE_OPERATORS) do
        if text:sub(i, i + #symbol - 1) == symbol then unicode = {symbol, operator}; break end
      end
    end
    if unicode then
      add("op", unicode[2], i, i + #unicode[1] - 1); i = i + #unicode[1]
    elseif c:match("%s") then
      i = i + 1
    elseif c:match("%d") or (c == "." and text:sub(i + 1, i + 1):match("%d")) then
      local s, e = text:find("^%d*%.?%d*", i)
      local exp_s, exp_e = text:find("^[eE][+-]?%d+", e + 1)
      if exp_s then e = exp_e end
      add("num", tonumber(text:sub(s, e)) + 0.0, s, e)
      i = e + 1
    elseif c:match("[%a_]") then
      local s, e = text:find("^[%a_][%w_]*", i)
      add("name", text:sub(s, e), s, e)
      i = e + 1
    else
      local three, two = text:sub(i, i + 2), text:sub(i, i + 1)
      if three == "..." then
        add("op", "...", i, i + 2); i = i + 3
      elseif two == ".." then
        add("op", "..", i, i + 1); i = i + 2
      elseif three == "%/%" then
        add("op", "//", i, i + 2); i = i + 3
      elseif two == "%%" then
        add("op", "%", i, i + 1); i = i + 2
      elseif two == "//" then
        add("op", "//", i, i + 1); i = i + 2
      elseif two == "**" then
        add("op", "^", i, i + 1); i = i + 2
      elseif c == "%" then
        local nextchar = text:match("^%s*(.)", i + 1)            -- an operand after it: the remainder; else a percent sign
        if nextchar and nextchar:match("[%w_%.%(|%+%-]") then add("op", "%", i, i) end
        i = i + 1
      elseif c:match("[%+%-%*/%^%(%),|]") then
        add("op", c, i, i); i = i + 1
      else
        fail("'" .. c .. "' is not arithmetic")
      end
    end
  end
  tokens[#tokens + 1] = {kind = "end", from = n + 1, to = n + 1}
  return tokens
end

local NAMED = {}               -- name -> its statements, in order
local function aggregate(name)
  return (SOFT[name] and name ~= "gcrit") or name == "min" or name == "max"
end

-- A range must occupy a whole argument of an aggregate. Expand only after registration,
-- stopping at the first undefined name even for an enormous upper bound. A syntax probe
-- needs just the endpoints, since definitions below this use may not have been read yet.
local function families(text, probe)
  if not text:find("..", 1, true) then return text end
  local tokens, calls, out, start = tokenize(text), {}, {}, 1
  for i, t in ipairs(tokens) do
    if t.value == "(" then
      calls[#calls + 1] = i > 1 and aggregate(tokens[i - 1].value) or false
    elseif t.value == ")" then
      calls[#calls] = nil
    elseif t.value == ".." then
      local a, b = tokens[i - 1], tokens[i + 1]
      if not calls[#calls] or not a or a.kind ~= "name" or b.kind ~= "name"
          or (tokens[i - 2].value ~= "(" and tokens[i - 2].value ~= ",")
          or (tokens[i + 2].value ~= ")" and tokens[i + 2].value ~= ",") then
        fail("expected a name family such as mean(ppm1..ppm9)")
      end
      local left, first = a.value:match("^(.-)(%d+)$")
      local right, last = b.value:match("^(.-)(%d+)$")
      local lo, hi = math.tointeger(tonumber(first)), math.tointeger(tonumber(last))
      if not lo or not hi or left ~= right or lo > hi or tostring(lo) ~= first or tostring(hi) ~= last then
        fail("expected an ascending name family such as ppm1..ppm9")
      end
      out[#out + 1] = text:sub(start, a.from - 1)
      if probe then
        out[#out + 1] = a.value .. ", " .. b.value
      else
        for n = lo, hi do
          local name = left .. n
          if n ~= lo then out[#out + 1] = ", " end
          out[#out + 1] = name
          if not NAMED[name] or n == hi then break end
        end
      end
      start = b.to + 1
    end
  end
  out[#out + 1] = text:sub(start)
  return table.concat(out)
end

local function evaluate(text, lookup)
  local tokens = tokenize(text)
  local position = 1
  local expression

  local function peek() return tokens[position] end
  local function take() position = position + 1; return tokens[position - 1] end
  local function is_op(token, ...)
    if token.kind ~= "op" then return false end
    for _, value in ipairs({...}) do if token.value == value then return true end end
    return false
  end
  local function expect(value)
    if not is_op(peek(), value) then fail("expected '" .. value .. "'") end
    take()
  end

  local unary

  local function atom()
    local token = take()
    if token.kind == "num" then return token.value end
    if token.kind == "name" then
      if is_op(peek(), "(") then
        local f = FUNCTIONS[token.value]
        if not f then fail("'" .. token.value .. "' is not a function pdfmd knows") end
        take()
        local args = {}
        if not is_op(peek(), ")") then
          repeat args[#args + 1] = expression() until not (is_op(peek(), ",") and take())
        end
        expect(")")
        return finite(f(args))
      end
      local constant = CONSTANTS[token.value]
      if constant ~= nil then return constant end
      if not lookup then fail("'" .. token.value .. "' is not a number or a name pdfmd knows") end
      return finite(lookup(token.value))
    end
    if is_op(token, "(") then
      local value = expression()
      expect(")")
      return value
    end
    if is_op(token, "|") then
      local value = expression()
      expect("|")
      return math.abs(value)
    end
    fail(token.kind == "end" and "the expression ends too soon" or ("unexpected '" .. tostring(token.value) .. "'"))
  end

  local function power()
    local base = atom()
    if is_op(peek(), "^") then
      take()
      return finite(base ^ unary())                           -- right to left: 2^3^2 is 2^(3^2); 2^-1 works
    end
    return base
  end

  unary = function()
    if is_op(peek(), "-") then take(); return -unary() end
    if is_op(peek(), "+") then take(); return unary() end
    return power()
  end

  local function term()
    local value = unary()
    while is_op(peek(), "*", "/", "%", "//") do
      local operator = take().value
      local right = unary()
      if operator == "*" then
        value = value * right
      else
        if right == 0 then fail("division by zero") end
        if operator == "/" then value = value / right
        elseif operator == "%" then value = value % right
        else value = math.floor(value / right) + 0.0 end
      end
      finite(value)
    end
    return value
  end

  expression = function()
    local value = term()
    while is_op(peek(), "+", "-") do
      local operator = take().value
      local right = term()
      value = operator == "+" and value + right or value - right
      finite(value)
    end
    return value
  end

  local value = expression()
  if peek().kind ~= "end" then fail("unexpected '" .. tostring(peek().value) .. "'") end
  return finite(value)
end

-- ---------------------------------------------------------------------------------------------------------------------
-- Showing a number

-- 20 and not 20.0; up to 7 significant digits, no trailing zeros; -0 is 0
local function show_plain(x)
  if x == 0 then return "0" end
  if x == math.floor(x) and math.abs(x) < 1e15 then return string.format("%.0f", x) end
  return (string.format("%.7g", x))
end

local function clean_zero(text) return (text:gsub("^%-(0%.?0*)$", "%1")) end

-- fmt: nil (plain), {kind = "sf", n = 4}: 4 significant figures (20.60, 0.02027, trailing zeros kept; the digits before
-- the point are never dropped, 1049 at 3sf is 1049), {kind = "dp", n = 2}: 2 decimal places (20.60)
local function show(x, fmt)
  if not fmt then return show_plain(x) end
  if fmt.kind == "dp" then return clean_zero(string.format("%." .. fmt.n .. "f", x)) end
  if x == 0 then return fmt.n > 1 and ("0." .. string.rep("0", fmt.n - 1)) or "0" end
  local mantissa_exponent = string.format("%." .. (fmt.n - 1) .. "e", x)
  local exponent = tonumber(mantissa_exponent:match("e([+-]%d+)$"))
  if exponent >= 15 or exponent < -6 then return (mantissa_exponent:gsub("e([+-])0*(%d)", "e%1%2")) end
  local decimals = fmt.n - 1 - exponent
  if decimals < 0 then decimals = 0 end
  return clean_zero(string.format("%." .. decimals .. "f", x))
end

local function parse_fmt(text)
  local number, kind = text:match("^%s*(%d+)%s*(%a%a)%s*$")
  if not number or (kind ~= "sf" and kind ~= "dp") then
    fail("'" .. text .. "' is not a number format (4sf: four significant figures, 2dp: two decimal places)")
  end
  local n = tonumber(number)
  if kind == "sf" and (n < 1 or n > 15) then fail("sf takes 1 to 15 significant figures") end
  if kind == "dp" and n > 15 then fail("dp takes 0 to 15 decimal places") end
  return {kind = kind, n = n}
end

-- ---------------------------------------------------------------------------------------------------------------------
-- Statements and variables
--
-- A text is read as statements. `[names =] EXPRESSION = {ans[:fmt]}` calculates and prints; `names = EXPRESSION` alone
-- (a span without {ans}) only stores; a lone `EXPRESSION` prints its value. `<-` assigns like `=`. Names are plain
-- identifiers (C_EDTA, ppm1); anything before them that is not one (`Run 1: V`) is a label and is left as written. A name
-- refers to the nearest definition above its use, else to the first below it, so Results may cite what Calculations defines.
--
-- More than one {ans} in a text: after text that ends in = it is a new calculation, whose expression is the longest tail of
-- that text that reads as one (`so round(n) = {ans:0dp}`: the words before `round(n)` are prose); after text that does not
-- end in = it repeats the value just printed in its own format (`= {ans:1dp}, so {ans:0dp}`).
--
-- {subs} between two = signs prints the expression with each name replaced by its value, written to the digits the name
-- was defined with (the computation always uses the full value): `ppm = C * V = {subs} = {ans:2dp}`. With
-- calc: {subs: true} every {ans} that follows an expression holding names gets that substituted copy in front of it;
-- {nosubs} (or {subs:off}) anywhere in the text turns it off for that text.

local DEFAULT_FMT = nil
local AUTO_SUBS = false
local AUTO_EXP, SHORTEN = false, true
local ARROW = true                                           -- print the assignment arrow `<-` as U+2190 (calc: {arrow: false} keeps the typed `<-`)
local SPACE, CENTER = nil, false                         -- pdfmd-calc-space / pdfmd-calc-align (3.30.14), see framed
local NOINDENT = false                                  -- "lines" or "all", from pdfmd-calc-noindent (3.30.9, lines 3.33.18), see attributes_of
local STATEMENTS = {}          -- every statement, in document order (id = position)
local TYPESET = false            -- false, "inline" or "display" (set from the writer and pdfmd-calc-typeset)
local GREEK = {}                 -- the Greek names a typeset formula draws as letters: name -> its TeX command
for word in ([[alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi rho sigma
  tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega]]):gmatch("%a+") do
  GREEK[word] = "\\" .. word
end
local CONSTANTS_END = 0       -- the statements up to this id come from the constants file (known after pass 1)
local OCCURRENCES = {}         -- the n-th place in the document that holds statements -> its statements and text
local BUILT_NOW = false        -- between the marks `pdfmd-calc-mark-in` and `-out` (a names-only pass over a whole document, see halves)
local BUILT_SLOT = 0           -- selected runs seen so far; unbuilt statements between runs belong to that gap
local CONTEXTS = {}             -- original hidden expressions at each selected run
local LAST_IN, LAST_OUT        -- how many statements stood above the last part built, and up to its end (nil: no marks in the text)
local pass = 1
local occurrence = 0

local function reason_of(err) return type(err) == "table" and err.calc or tostring(err) end

-- the pieces of a text between = and <- signs
local function split_equals(text)
  local parts, starts, start, from = {}, {}, 1, 1
  while true do
    local at = text:find("[=<]", from)
    if not at then parts[#parts + 1] = text:sub(start); starts[#starts + 1] = start; break end
    if text:sub(at, at) == "=" then
      parts[#parts + 1] = text:sub(start, at - 1); starts[#starts + 1] = start; start = at + 1; from = start
    elseif text:sub(at, at + 1) == "<-" then
      parts[#parts + 1] = text:sub(start, at - 1); starts[#starts + 1] = start; start = at + 2; from = start
    else
      from = at + 1
    end
  end
  return parts, starts
end

local function trim(text) return (text:gsub("^%s+", ""):gsub("%s+$", "")) end

local function is_identifier(text) return text:match("^[%a_][%w_]*$") ~= nil end

-- does `text` read as an expression? (a value a name might take does not matter; a division by zero is still an expression)
local SYNTAX_ERRORS = {"^unexpected", "^expected", "ends too soon", "is not arithmetic", "is not a function pdfmd knows",
  "is not a number or a name"}
local function parses(text)
  local ok, err = pcall(function() evaluate(families(text, true), function() return 1.2345678 end) end)
  if ok then return true end
  local reason = reason_of(err)
  for _, pattern in ipairs(SYNTAX_ERRORS) do
    if reason:find(pattern) then return false end
  end
  return true
end

-- the longest tail of `piece` that is an expression: ", so round(n)" -> "round(n)"
local function tail_expression(piece)
  piece = trim((piece:gsub("^[%s,;:]+", "")))
  local starts = {1}
  for at in piece:gmatch("%s()%S") do starts[#starts + 1] = at end
  for _, at in ipairs(starts) do
    local candidate = piece:sub(at)
    if parses(candidate) then return candidate end
  end
  fail("'" .. piece .. "' holds no expression to calculate")
end

-- every {ans[:fmt]}, {exp}, {subs}, {subs:off} and {nosubs} of a text, in order
local function find_markers(text)
  local list, position = {}, 1
  while true do
    local s, e, word, spec = text:find("{(%a+)([^}]*)}", position)
    if not s then break end
    if word == "ans" then
      if spec ~= "" and spec:sub(1, 1) ~= ":" then fail("'{ans" .. spec .. "}': a format goes after a colon, {ans:4sf}") end
      list[#list + 1] = {kind = "ans", s = s, e = e, spec = spec}
    elseif (word == "subs" or word == "exp") and spec == "" then
      list[#list + 1] = {kind = word, s = s, e = e}
    elseif (word == "subs" and spec:lower() == ":off") or (word == "nosubs" and spec == "") then
      list[#list + 1] = {kind = "nosubs", s = s, e = e}
    end
    position = e + 1
  end
  return list
end

-- the statements of `text`; `default` is the format a {=4sf} after a span gave. Returns the statements, whether the text has
-- an {ans}, the edits that remove {nosubs}, and whether {nosubs} was there.
local function read_statements(text, default)
  local statements, edits, nosubs = {}, {}, false
  local function add(piece, kind, fmt, base)     -- kind: "plain" (no {ans}), "first" or "later" {ans} of the text
    local parts, starts = split_equals(piece)    -- base: where the piece starts in the text (nil: not known, see statement.from)
    local statement = {fmt = fmt or default, names = {}, placeholder = kind ~= "plain"}
    local named_at                                -- where the first name stands in the piece
    for index = 1, #parts - 1 do
      local part = trim(parts[index])
      if kind == "plain" then
        if not is_identifier(part) then fail("'" .. part .. "' is not a name; a name is letters, digits and _, such as C_EDTA") end
        statement.names[#statement.names + 1] = part
      else
        local name
        if kind == "first" then
          name = is_identifier(part) and part or part:match("[:;,]%s*([%a_][%w_]*)$")     -- `Run 1: V` names V
        else
          local word = part:match("(%S+)$")                                          -- `, so n2` names n2
          name = word and is_identifier(word) and word or nil
        end
        if name then
          statement.names[#statement.names + 1] = name
          named_at = named_at or (starts[index] + #parts[index] - #parts[index]:match("%s*$") - #name)   -- a name ends its part
        end
      end
    end
    statement.expr = kind == "later" and tail_expression(parts[#parts]) or trim(parts[#parts])
    if statement.expr == "" then fail("there is nothing to calculate before the =") end
    if base then          -- statement.from: the byte of the text where the typeset formula of this statement starts (3.32.14)
      local last = parts[#parts]
      local expression_at = kind == "later" and (starts[#parts] + #last - #last:match("%s*$") - #statement.expr)
        or (starts[#parts] + #last:match("^%s*"))
      statement.from = base + (named_at or expression_at) - 1
    end
    for _, name in ipairs(statement.names) do
      if (FUNCTIONS[name] and not SOFT[name]) or CONSTANTS[name] then fail("'" .. name .. "' is built in; choose another name") end
    end
    statements[#statements + 1] = statement
    return statement
  end
  local markers = find_markers(text)
  local found, previous, pending = false, nil, nil
  local position, segment = 1, ""
  local segment_at, shifted = 1, false                 -- where the segment starts in the text; a {nosubs} inside moves what follows
  for _, marker in ipairs(markers) do
    if segment == "" then segment_at, shifted = position, false end
    segment = segment .. text:sub(position, marker.s - 1)
    position = marker.e + 1
    if marker.kind == "nosubs" then
      shifted = true
      nosubs = true
      edits[#edits + 1] = {s = marker.s, e = marker.e, text = "", swallow = true}
    elseif marker.kind == "subs" or marker.kind == "exp" then
      segment_at = segment_at + #segment:match("^%s*")
      segment = trim(segment)
      if segment:sub(-1) ~= "=" then segment = segment .. " =" end
      local _, stop = text:find("^%s*=", position)                  -- the = after {subs} is the one before {ans}: already there
      if stop then position = stop + 1 end
      if pending then
        if pending.kind ~= "exp" or marker.kind ~= "subs" then fail("expected {exp} before {subs}") end
        marker.exp = pending
      end
      pending = marker
    else
      found = true
      local fmt = nil
      if marker.spec ~= "" then fmt = parse_fmt(marker.spec:sub(2)) end
      local piece = trim(segment)
      local piece_at = not shifted and segment_at + #segment:match("^%s*") or nil
      segment = ""
      local statement
      if previous and piece:sub(-1) ~= "=" then                      -- the value just printed, in another format
        local source = previous.repeat_of or previous
        statement = {fmt = fmt or default, names = {}, expr = source.expr, repeat_of = source, placeholder = true}
        statements[#statements + 1] = statement
        if pending then fail("{" .. pending.kind .. "} has to stand in front of an {ans} that follows its own expression") end
      else
        if piece:sub(-1) ~= "=" then fail("{ans} has to come right after an =, as in `2 + 2 = {ans}`") end
        statement = add(piece:sub(1, -2), previous and "later" or "first", fmt,
          piece_at)
      end
      statement.start, statement.stop = marker.s, marker.e
      statement.working, pending = pending, nil
      previous = statement
    end
  end
  if pending then fail("{" .. pending.kind .. "} has to stand in front of an {ans} that follows its own expression") end
  if not found then add(text, "plain", nil) end
  return statements, found, edits, nosubs
end

local function resolve(name, id)
  local list = NAMED[name]
  if not list then fail("'" .. name .. "' is not defined; give it a value with `" .. name .. " = 2 + 2`{=} somewhere") end
  local chosen = list[1]
  for _, statement in ipairs(list) do
    if statement.id < id then chosen = statement end
  end
  return chosen
end

local function value_of(statement)
  if statement.repeat_of then return value_of(statement.repeat_of) end
  if statement.value ~= nil then return statement.value end
  if statement.failure then fail(statement.failure) end
  if statement.busy then fail("'" .. (statement.names[1] or statement.expr) .. "' depends on itself") end
  statement.busy = true
  local ok, result = pcall(function()
    statement.listed = families(statement.expr)
    return evaluate(statement.listed, function(name) return value_of(resolve(name, statement.id)) end)
  end)
  statement.busy = nil
  if not ok then
    local reason = reason_of(result)
    statement.failure = statement.names[1] and ("'" .. statement.names[1] .. "' could not be computed: " .. reason) or reason
    fail(statement.failure)
  end
  statement.value = result
  return result
end

-- {upright:s,V} and {italic:el,DNA} (3.32.17): the pieces of names that one text's typeset formulas set upright or italic against
-- the default and the document's lists. They are taken out of the text before it is read, with the one space next to them
-- when that leaves two (or none at the end). Returns the clean text, {piece = style}, and the ranges removed (in the original).
local STYLE_MARKER = "{(%a+):([^}]*)}"

local function trim_style_piece(piece)
  -- Lua's %s does not include Unicode White_Space. Keep internal spaces
  -- so that validation still rejects two names without a comma.
  return trim((piece:gsub(utf8.charpattern, function(character)
    local code = utf8.codepoint(character)
    if code == 0x0085 or code == 0x00A0 or code == 0x1680 or (code >= 0x2000 and code <= 0x200A)
      or code == 0x2028 or code == 0x2029 or code == 0x202F or code == 0x205F or code == 0x3000 then
      return " "
    end
  end)))
end

-- 3.35.56: a Greek piece in {upright: ...}, {italic: ...} or the document's lists is never styled (a technical limit: texmath and
-- pdfLaTeX have no \upalpha), so say so, once, when the build typesets (otherwise the lists are inert for every piece).
local function warn_greek_style(where, pieces)
  if not TYPESET then return end
  local found = {}
  for _, piece in ipairs(pieces) do if GREEK[piece] then found[#found + 1] = piece end end
  if #found == 0 then return end
  io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:calc.lua:calc-greek-style] " or "",
    "WARN  calc-greek-style: ", where, " names ", #found == 1 and "a Greek piece" or "Greek pieces", " (", table.concat(found, ", "),
    "); Greek names keep the writer's default style in a typeset formula, so the style is ignored for them.\n")
end

local function strip_styles(text, styles)
  styles = styles or {}
  local removed, out, position, from = {}, {}, 1, 1
  while true do
    local s, e, word, list = text:find(STYLE_MARKER, from)
    if not s then break end
    from = e + 1
    if word == "upright" or word == "italic" then
      local named = {}
      for piece in (list .. ","):gmatch("([^,]*),") do
        piece = trim_style_piece(piece)
        if not piece:match("^%a+$") then
          fail("'{" .. word .. ":" .. list .. "}' takes pieces of names that are letters, comma separated, as {" .. word .. ": V, el}")
        end
        if styles[piece] and styles[piece] ~= word then fail("'" .. piece .. "' is both {upright:...} and {italic:...} in one text") end
        styles[piece] = word
        named[#named + 1] = piece
      end
      if pass == 1 then warn_greek_style("`{" .. word .. ":" .. list .. "}`", named) end
      local first = s
      if text:sub(s - 1, s - 1):match("%s") and (e == #text or text:sub(e + 1, e + 1):match("%s")) then first = s - 1 end
      out[#out + 1] = text:sub(position, first - 1)
      removed[#removed + 1] = {s = first, e = e, marker = s}
      position = e + 1
    end
  end
  out[#out + 1] = text:sub(position)
  return table.concat(out), styles, removed
end

-- edits over a record's clean text as edits over the text it came from: each edit moved past the ranges removed in front of it,
-- and the removals themselves (except those an edit already covers)
local function to_original(record, edits)
  local moved = {}
  local function at(position)
    local shift, taken = 0, 0
    for _, range in ipairs(record.removed) do
      if position >= range.s - taken then shift = shift + (range.e - range.s + 1) end
      taken = taken + (range.e - range.s + 1)
    end
    return position + shift
  end
  for _, edit in ipairs(edits) do moved[#moved + 1] = {s = at(edit.s), e = at(edit.e), text = edit.text, swallow = edit.swallow} end
  local covered = #moved
  for _, range in ipairs(record.removed) do
    local inside = false
    for index = 1, covered do if moved[index].s <= range.s and range.e <= moved[index].e then inside = true end end
    if not inside then moved[#moved + 1] = {s = range.marker, e = range.e, text = "", marker = true} end
  end
  table.sort(moved, function(a, b) return a.s < b.s end)
  return moved
end

-- pass 1: record the statements of a text; returns the occurrence
local function register(text, default, trailing_styles)
  occurrence = occurrence + 1
  local clean, styles, removed = text, {}, {}
  local ok, statements, found, edits, nosubs = pcall(strip_styles, text)
  if ok then
    clean, styles, removed = statements, found, edits
    if trailing_styles then ok, statements = pcall(strip_styles, trailing_styles, styles) end
    if ok then ok, statements, found, edits, nosubs = pcall(read_statements, clean, default) end
  end
  local record = {text = clean, original = text, styles = styles, removed = removed, found = found,
    built = BUILT_NOW, slot = BUILT_SLOT, default = default}
  if ok then
    record.statements, record.edits, record.nosubs = statements, edits, nosubs
    for _, statement in ipairs(statements) do
      STATEMENTS[#STATEMENTS + 1] = statement
      statement.id = #STATEMENTS
      statement.built = BUILT_NOW
      statement.slot = BUILT_SLOT
      statement.source = text                                    -- the text of the place that holds it (pdfmd --check finds its line by it)
      for _, name in ipairs(statement.names) do
        NAMED[name] = NAMED[name] or {}
        table.insert(NAMED[name], statement)
      end
    end
  else
    record.error = reason_of(statements)
  end
  OCCURRENCES[occurrence] = record
  return record
end

-- pass 2: the n-th occurrence again; returns its record, or nil and a reason
local function fetch(text)
  occurrence = occurrence + 1
  local record = OCCURRENCES[occurrence]
  if not record or record.original ~= text then return nil, "internal: the passes disagree about this place" end
  if record.error then return nil, record.error end
  return record
end

-- the expression of a statement with every name replaced by its value, in the digits that name was defined with; and
-- whether any name was replaced. A negative value gets parentheses unless nothing before it could take it for a sign.
local function substitute(statement, text)
  local tokens = tokenize(text)
  local out, position, changed = {}, 1, false
  for index, token in ipairs(tokens) do
    if token.kind == "name" then
      local following = tokens[index + 1]
      local call = following and following.kind == "op" and following.value == "("
      if not call and CONSTANTS[token.value] == nil and (SOFT[token.value] or not FUNCTIONS[token.value]) then
        local source = resolve(token.value, statement.id)
        local value = value_of(source)
        local shown = show(value, source.fmt or DEFAULT_FMT)
        if shown:sub(1, 1) == "-" then
          local before = tokens[index - 1]
          local open = not before or (before.kind == "op" and (before.value == "(" or before.value == ","))
          local power = following and following.kind == "op" and following.value == "^"
          if not open or power then shown = "(" .. shown .. ")" end
        end
        out[#out + 1] = text:sub(position, token.from - 1)
        out[#out + 1] = shown
        position = token.to + 1
        changed = true
      end
    end
  end
  out[#out + 1] = text:sub(position)
  return table.concat(out), changed
end

-- Display only. Summands and a mean used as a factor must keep their grouping.
local function working_call(name, args, whole)
  local count = #args
  if SHORTEN and args[2] then
    local preview = {args[1], args[2], "...", args[count]}
    if #preview < count then args = preview end
  end
  if name == "sum" or name == "mean" then
    local sum = "(" .. table.concat(args, " + ") .. ")"
    if name == "sum" then return sum end
    local mean = sum .. " / " .. count
    return whole and mean or "(" .. mean .. ")"
  end
  local list = table.concat(args, ", ")
  if name == "sd" or name == "stdev" or name == "var" then
    local variance = "ss(" .. list .. ") / " .. (count - 1)
    if name == "var" then return whole and variance or "(" .. variance .. ")" end
    return "sqrt(" .. variance .. ")"
  end
  return name .. "(" .. list .. ")"
end

-- The evaluator has already checked the expression. Use its token boundaries to
-- expand nested calls without splitting at a comma inside another function.
local function working_expression(text)
  local tokens, found = tokenize(text), false
  local function expand(first, last)
    local out, start, i = {}, tokens[first].from, first
    while i <= last do
      local t = tokens[i]
      if t.kind == "name" and aggregate(t.value) and tokens[i + 1].value == "(" then
        found = true
        local args, depth, arg = {}, 0, i + 2
        out[#out + 1] = text:sub(start, t.from - 1)
        i = arg
        while i <= last do
          local v = tokens[i].value
          if depth == 0 and (v == "," or v == ")") then
            args[#args + 1] = expand(arg, i - 1)
            if v == ")" then break end
            arg = i + 1
          elseif v == "(" then depth = depth + 1
          elseif v == ")" then depth = depth - 1 end
          i = i + 1
        end
        out[#out + 1] = working_call(t.value, args, t == tokens[1] and i == #tokens - 1)
        start = tokens[i].to + 1
      end
      i = i + 1
    end
    out[#out + 1] = text:sub(start, tokens[last + 1].from - 1):gsub("%s+$", "")
    return table.concat(out)
  end
  local result = expand(1, #tokens - 1)
  return result, found
end

local function working_edits(statement, nosubs, edits, shown)
  local marker, text = statement.working, statement.listed
  if statement.repeat_of or not (marker or AUTO_EXP or (AUTO_SUBS and not nosubs)) then return shown end
  local names, has_call = working_expression(text)
  if not has_call then
    if not marker and (not AUTO_SUBS or nosubs) then return shown end
    names = text
  end
  local expand = has_call and (AUTO_EXP or (marker and (marker.kind == "exp" or marker.exp)))
  local values, changed = substitute(statement, names)
  local steps = {}
  if marker and marker.exp then
    edits[#edits + 1] = {s = marker.exp.s, e = marker.exp.e, text = names}
  elseif expand and names ~= statement.expr then
    steps[#steps + 1] = names
  end
  if has_call and not expand and not nosubs and text == statement.expr and names ~= text then
    local old, replaced = substitute(statement, text)
    if marker or replaced then
      steps[#steps + 1] = old
      if not statement.warned then
        io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:calc.lua:calc-aggregate] " or "",
          "WARN  calc-aggregate: `", text, "` keeps its substitution and adds the working. Use {exp} for explicit expansion.\n")
        statement.warned = true
      end
    end
  end
  if (marker and marker.kind == "subs") or (changed and not nosubs and #tokenize(text) > 2 and values ~= shown) then
    if steps[#steps] ~= values then steps[#steps + 1] = values end
  end
  if marker then
    if #steps == 0 then steps[1] = names end
    edits[#edits + 1] = {s = marker.s, e = marker.e, text = table.concat(steps, " = ")}
  elseif #steps > 0 then
    return table.concat(steps, " = ") .. " = " .. shown
  end
  return shown
end

-- what each {ans}, {exp}, {subs} and {nosubs} of a record is replaced by
local function edits_of(record, default, for_maths)
  local edits = {}
  for _, edit in ipairs(record.edits) do edits[#edits + 1] = edit end
  for _, statement in ipairs(record.statements) do
    local shown = show(value_of(statement), statement.fmt or default)
    shown = working_edits(statement, record.nosubs, edits, shown)
    edits[#edits + 1] = {s = statement.start, e = statement.stop, text = shown}
  end
  if ARROW and not for_maths then               -- `x <- a * b = {ans}` prints x ← a * b = ...; the text after the last {ans} stays
    local limit, at = 0, 1
    for _, statement in ipairs(record.statements) do
      if statement.stop and statement.stop > limit then limit = statement.stop end
    end
    while true do
      local found = record.text:find("<-", at, true)
      if not found or found > limit then break end
      edits[#edits + 1] = {s = found, e = found + 1, text = "\u{2190}"}
      at = found + 2
    end
  end
  table.sort(edits, function(a, b) return a.s < b.s end)
  return edits
end

-- the text with the edits put in
local function splice(text, edits)
  local out, position = {}, 1
  for _, edit in ipairs(edits) do
    local s = edit.s
    if edit.swallow and s > position and text:sub(s - 1, s - 1):match("%s") then s = s - 1 end
    out[#out + 1] = text:sub(position, s - 1)
    out[#out + 1] = edit.text
    position = edit.e + 1
  end
  out[#out + 1] = text:sub(position)
  return table.concat(out)
end

-- the text of a record with each {ans} replaced by its value (or, with no {ans}: the value, or nothing for a stored one)
local function render(record, default)
  if record.found then return trim(splice(record.text, edits_of(record, default))) end
  local statement = record.statements[1]
  local value = value_of(statement)
  if #statement.names > 0 then return "" end
  local fmt = statement.fmt
  if not fmt and is_identifier(statement.expr) and NAMED[statement.expr] then
    fmt = resolve(statement.expr, statement.id).fmt
  end
  return show(value, fmt or default)
end

local WARNED = 0                                       -- how many places pass 2 could not evaluate (summed up at the end)

local function warn(diagnostic_prefix, shown, reason, kept)
  if pass == 2 then WARNED = WARNED + 1 end
  io.stderr:write(os.getenv("PDFMD_LUA_IDS") and diagnostic_prefix or "", string.format("WARN  calc: %s is not evaluated (%s); %s\n", shown, reason, kept))
end

-- ---------------------------------------------------------------------------------------------------------------------
-- Typeset output (3.32.14; `calc: {typeset: true}`, off by default)
--
-- A line that prints a calculation (`Total DNA: m = c_s * V_el = {ans} ng`) is split in three: the label in front of the first
-- name stays text, the formula (the names through the value) becomes maths, and what follows (the unit) stays text, joined to
-- the value by a no-break space. The formula is one Math node per `=`, with a space between them, so that a long line can break
-- in front of an = (TeX breaks inline maths only after a relation): `m`, `= c_s \cdot V_{\mathrm{el}}`, `= 28.07 \cdot 75`, `= 2105.25`.
-- Math nodes (not raw LaTeX) so that every writer with maths typesets them: LaTeX, Typst, HTML, Word, OpenDocument. The other
-- writers (Markdown, plain text, ...) keep the text. Names: a subscript after the first _ (one letter italic, a word upright;
-- digits after the letters are a subscript too: A260_s is A with 260, s below), Greek names are letters, other words upright.
-- `*` is a centred dot, `^` a superscript, sqrt/abs/floor/ln/sin the usual signs, e-notation `1.2e-5` is 1.2 x 10^-5.

local NBSP = "\u{00A0}"

local MATH_WRITERS = {latex = true, beamer = true, typst = true, html = true, html4 = true, html5 = true, epub = true,
  epub2 = true, epub3 = true, revealjs = true, slidy = true, slideous = true, s5 = true, dzslides = true,
  chunkedhtml = true, docx = true, odt = true, opendocument = true}

-- A piece of a name (the base's letters, or a word after an _) is set italic when it is one letter and upright when it is longer;
-- `calc: {typeset-upright: [...], typeset-italic: [...]}` (STYLE: piece -> "upright"|"italic") names the exceptions. An upright
-- piece is \mathrm{...}; an italic word of several letters is \mathit{...} (one word, not the letters as separate variables).
local STYLE = {}
local LINE_STYLE = nil      -- the same for the line being typeset ({upright:s} and {italic:el} in its text; wins over STYLE)

local function tex_word(word)
  local style = (LINE_STYLE and LINE_STYLE[word]) or STYLE[word] or (#word == 1 and "italic" or "upright")
  if style == "upright" then return "\\mathrm{" .. word .. "}" end
  return #word == 1 and word or "\\mathit{" .. word .. "}"
end

local function tex_label(word)
  if GREEK[word] then return GREEK[word] end
  if word:match("^%d+$") then return word end
  return tex_word(word)
end

local function tex_name(name)
  if name == "Inf" then return "\\infty" end
  local pieces = {}
  for piece in name:gmatch("[^_]+") do pieces[#pieces + 1] = piece end
  if #pieces == 0 then return "\\mathrm{" .. name:gsub("_", "\\_") .. "}" end
  local letters, digits = pieces[1]:match("^(%a+)(%d*)$")
  local head
  if not letters then head = "\\mathrm{" .. pieces[1] .. "}"
  elseif GREEK[letters] then head = GREEK[letters]
  else head = tex_word(letters) end
  local subs = {}
  if digits and digits ~= "" then subs[1] = digits end
  for index = 2, #pieces do subs[#subs + 1] = tex_label(pieces[index]) end
  if #subs > 0 then head = head .. "_{" .. table.concat(subs, ",") .. "}" end
  return head
end

local function tex_number(text)
  local mantissa, exponent = text:match("^(.-)[eE]([+-]?%d+)$")
  if not mantissa then return text end
  local power = tostring(math.tointeger(tonumber(exponent)) or exponent)
  if mantissa == "1" then return "10^{" .. power .. "}" end
  return "{" .. mantissa .. "\\times 10^{" .. power .. "}}"
end

-- tokens of a formula: {k = "num"|"name"|"op"|"pct", v = text}
local function lex(text)
  local tokens, i, n = {}, 1, #text
  local function add(kind, value) tokens[#tokens + 1] = {k = kind, v = value} end
  while i <= n do
    local c = text:sub(i, i)
    local unicode
    if c:byte() >= 0x80 then
      for symbol, operator in pairs(UNICODE_OPERATORS) do
        if text:sub(i, i + #symbol - 1) == symbol then unicode = {symbol, operator}; break end
      end
    end
    if unicode then
      add("op", unicode[2]); i = i + #unicode[1]
    elseif c:match("%s") then
      i = i + 1
    elseif c:match("%d") or (c == "." and text:sub(i + 1, i + 1):match("%d")) then
      local s, e = text:find("^%d*%.?%d*", i)
      local _, exp_e = text:find("^[eE][+-]?%d+", e + 1)
      if exp_e then e = exp_e end
      add("num", text:sub(s, e)); i = e + 1
    elseif c:match("[%a_]") then
      local s, e = text:find("^[%a_][%w_]*", i)
      add("name", text:sub(s, e)); i = e + 1
    else
      local three, two = text:sub(i, i + 2), text:sub(i, i + 1)
      if three == "..." then add("dots", "\\ldots "); i = i + 3
      elseif two == ".." then add("op", ".."); i = i + 2
      elseif three == "%/%" then add("op", "//"); i = i + 3
      elseif two == "%%" then add("op", "%"); i = i + 2
      elseif two == "//" then add("op", "//"); i = i + 2
      elseif two == "**" then add("op", "^"); i = i + 2
      elseif c == "%" then
        local nextchar = text:match("^%s*(.)", i + 1)
        add(nextchar and nextchar:match("[%w_%.%(|%+%-]") and "op" or "pct", "%"); i = i + 1
      elseif c:match("[%+%-%*/%^%(%),|]") then add("op", c); i = i + 1
      else fail("'" .. c .. "' is not arithmetic") end
    end
  end
  return tokens
end

local TEX_FUNCTIONS = {sin = "\\sin", cos = "\\cos", tan = "\\tan", cot = "\\cot", sec = "\\sec", csc = "\\csc",
  asin = "\\arcsin", acos = "\\arccos", atan = "\\arctan", sinh = "\\sinh", cosh = "\\cosh", tanh = "\\tanh",
  exp = "\\exp", ln = "\\ln", log = "\\log", log10 = "\\log_{10}", log2 = "\\log_{2}"}
local TEX_OPERATORS = {[".."] = "\\ldots ", ["+"] = "+", ["-"] = "-", ["*"] = "\\cdot ", ["/"] = "/", ["%"] = "\\mathbin{\\%}",
  ["//"] = "\\mathbin{/\\!/}"}

local function tex_call(name, args)
  local first = args[1] or ""
  if name == "sqrt" and #args == 1 then return "\\sqrt{" .. first .. "}" end
  if name == "cbrt" and #args == 1 then return "\\sqrt[3]{" .. first .. "}" end
  if name == "abs" and #args == 1 then return "\\lvert " .. first .. "\\rvert " end
  if name == "floor" and #args == 1 then return "\\lfloor " .. first .. "\\rfloor " end
  if name == "ceil" and #args == 1 then return "\\lceil " .. first .. "\\rceil " end
  if name == "factorial" and #args == 1 then
    return (first:match("^[%w%.]+$") and first or ("(" .. first .. ")")) .. "!"
  end
  return (TEX_FUNCTIONS[name] or ("\\operatorname{" .. name:gsub("_", "\\_") .. "}")) .. "(" .. table.concat(args, ",\\,") .. ")"
end

local tex_expr

local function tex_group(tokens, i)             -- tokens[i] is "(": the TeX inside the brackets and the index after ")"
  local inner, j = tex_expr(tokens, i + 1, ")")
  if not (tokens[j] and tokens[j].v == ")") then fail("a bracket is not closed") end
  return inner, j + 1
end

local function tex_operand(tokens, i)           -- a number, a name, a call, a group or |bars|, without a power
  local t = tokens[i]
  if not t then fail("the expression ends too soon") end
  if t.k == "num" then return tex_number(t.v), i + 1 end
  if t.k == "dots" then return t.v, i + 1 end
  if t.k == "name" then
    local following = tokens[i + 1]
    if following and following.k == "op" and following.v == "(" then
      local args, j = {}, i + 2
      while true do
        local text
        text, j = tex_expr(tokens, j, ")")
        args[#args + 1] = text
        if not tokens[j] then fail("a bracket is not closed") end
        if tokens[j].v == ")" then return tex_call(t.v, args), j + 1 end
        j = j + 1                                -- the comma
      end
    end
    return tex_name(t.v), i + 1
  end
  if t.k == "op" and t.v == "(" then
    local inner, j = tex_group(tokens, i)
    return "(" .. inner .. ")", j
  end
  if t.k == "op" and t.v == "|" then
    local inner, j = tex_expr(tokens, i + 1, "|")
    if not (tokens[j] and tokens[j].v == "|") then fail("a | is not closed") end
    return "\\lvert " .. inner .. "\\rvert ", j + 1
  end
  fail("'" .. tostring(t.v) .. "' is not where a number or a name belongs")
end

local function tex_exponent(tokens, i)           -- after ^: the TeX of the exponent (brackets dropped) and the index after it
  local sign = ""
  if tokens[i] and tokens[i].k == "op" and (tokens[i].v == "-" or tokens[i].v == "+") then sign = tokens[i].v; i = i + 1 end
  local text, j
  if tokens[i] and tokens[i].k == "op" and tokens[i].v == "(" then text, j = tex_group(tokens, i) else text, j = tex_operand(tokens, i) end
  if tokens[j] and tokens[j].k == "op" and tokens[j].v == "^" then
    local higher
    higher, j = tex_exponent(tokens, j + 1)
    text = text .. "^{" .. higher .. "}"
  end
  return sign .. text, j
end

local function tex_term(tokens, i)
  local t = tokens[i]
  if t.k == "pct" then return "\\%", i + 1 end
  if t.k == "op" and TEX_OPERATORS[t.v] then return TEX_OPERATORS[t.v], i + 1 end
  local operand, j = tex_operand(tokens, i)
  if tokens[j] and tokens[j].k == "op" and tokens[j].v == "^" then
    local exponent
    exponent, j = tex_exponent(tokens, j + 1)
    return "{" .. operand .. "}^{" .. exponent .. "}", j
  end
  return operand, j
end

tex_expr = function(tokens, i, closer)
  local out = {}
  while tokens[i] do
    local t = tokens[i]
    if t.k == "op" and (t.v == ")" or t.v == "," or (t.v == "|" and closer == "|")) then break end
    local piece
    piece, i = tex_term(tokens, i)
    out[#out + 1] = piece
  end
  if #out == 0 then fail("there is nothing to typeset") end
  return table.concat(out), i
end

local function tex_of(text)
  local tokens = lex(text)
  local tex, j = tex_expr(tokens, 1, nil)
  if tokens[j] then fail("a stray '" .. tostring(tokens[j].v) .. "'") end
  return tex
end

-- the formula `m = c_s * V_el = 28.07 * 75 = 2105.25` as TeX, one string per =
local function formula_chunks(formula)
  local parts, relation, start, from = {}, nil, 1, 1
  while true do
    local at = formula:find("[=<]", from)
    if not at then parts[#parts + 1] = {relation, formula:sub(start)}; break end
    if formula:sub(at, at) == "=" then
      parts[#parts + 1] = {relation, formula:sub(start, at - 1)}; relation = "="; start = at + 1; from = start
    elseif formula:sub(at, at + 1) == "<-" then
      parts[#parts + 1] = {relation, formula:sub(start, at - 1)}; relation = "\\leftarrow"; start = at + 2; from = start
    else
      from = at + 1
    end
  end
  local chunks = {}
  for _, part in ipairs(parts) do
    local tex = tex_of(part[2])
    chunks[#chunks + 1] = part[1] and (part[1] .. " " .. tex) or tex
  end
  return chunks
end

-- text for \text{...} (display mode)
local TEXT_ESCAPES = {["\\"] = "\\textbackslash{}", ["~"] = "\\textasciitilde{}", ["^"] = "\\textasciicircum{}"}
local function text_tex(text)
  return (text:gsub("[\\&%%$#_{}~^]", function(c) return TEXT_ESCAPES[c] or ("\\" .. c) end))
end

-- the text of text:sub(a, b) with the edits inside it put in
local function splice_range(text, edits, a, b)
  local inside = {}
  for _, edit in ipairs(edits) do
    if edit.s >= a and edit.e <= b then
      inside[#inside + 1] = {s = edit.s - a + 1, e = edit.e - a + 1, text = edit.text, swallow = edit.swallow}
    end
  end
  return splice(text:sub(a, b), inside)
end

-- prose as inlines; `glue`: the space before the first word becomes a no-break space (a value and its unit stay together)
local function add_text(out, s, glue)
  local i = 1
  while i <= #s do
    local a, b = s:find("^%s+", i)
    if a then
      if glue and i == 1 and b < #s then
        local _, e = s:find("^%S+", b + 1)
        out:insert(pandoc.Str(NBSP .. s:sub(b + 1, e))); i = e + 1
      else
        out:insert(pandoc.Space()); i = b + 1
      end
    else
      local _, e = s:find("^%S+", i)
      out:insert(pandoc.Str(s:sub(i, e))); i = e + 1
    end
  end
end

-- a record's text as inlines: its prose and its typeset formulas. Returns the inlines and whether they end with a formula
-- (a space that follows then has to be a no-break space); nil when there is nothing to typeset (no statement of the text
-- calculates something) or the formulas' places are not known (a {nosubs} in front). Raises when a formula cannot be typeset.
-- `atoms` (display mode, 3.32.15): what follows the text on its line, {text = "..."} and {math = "tex"}; the result is then one
-- DisplayMath holding everything, the prose as \text{...}, and nothing after it is left to the caller.
local function typeset_record(record, default, atoms)
  local formulas = 0
  for _, statement in ipairs(record.statements) do
    if statement.from then formulas = formulas + 1 elseif not statement.repeat_of then return nil end
  end
  if formulas == 0 then return nil end
  local text, edits = record.text, edits_of(record, default, true)     -- maths draws `<-` as \leftarrow itself
  local out, parts, position = pandoc.Inlines({}), {}, 1
  local function prose(s)
    if atoms then
      if s ~= "" then parts[#parts + 1] = "\\text{" .. text_tex(s) .. "}" end
    else
      add_text(out, s)
    end
  end
  for _, statement in ipairs(record.statements) do
    if statement.from then
      prose(splice_range(text, edits, position, statement.from - 1))
      local chunks = formula_chunks(splice_range(text, edits, statement.from, statement.stop))
      if atoms then
        parts[#parts + 1] = table.concat(chunks, " ")
      else
        for index, chunk in ipairs(chunks) do
          if index > 1 then out:insert(pandoc.Space()) end
          out:insert(pandoc.Math("InlineMath", chunk))
        end
      end
      position = statement.stop + 1
    end
  end
  local tail = splice_range(text, edits, position, #text)
  if atoms then
    local pending = tail
    local function flush() if pending ~= "" then parts[#parts + 1] = "\\text{" .. text_tex(pending) .. "}"; pending = "" end end
    for _, atom in ipairs(atoms) do
      if atom.math then flush(); parts[#parts + 1] = atom.math else pending = pending .. atom.text end
    end
    flush()
    return pandoc.Inlines({pandoc.Math("DisplayMath", table.concat(parts, " "))}), false
  end
  add_text(out, tail, true)
  while #out > 0 and out[1].t == "Space" do out:remove(1) end
  while #out > 0 and out[#out].t == "Space" do out:remove(#out) end
  return out, tail == ""
end

-- the inlines after a line's last marker as atoms for a display formula, or nil when one of them is not text or inline maths
local function after_atoms(items, from, to)
  local atoms = {}
  for index = from, to do
    local item = items[index]
    if item.t == "Str" then atoms[#atoms + 1] = {text = item.text}
    elseif item.t == "Space" then atoms[#atoms + 1] = {text = " "}
    elseif item.t == "Math" and item.mathtype == "InlineMath" then atoms[#atoms + 1] = {math = item.text}
    else return nil end
  end
  return atoms
end

-- typeset_record, or nil with a WARN (the text is printed as before) when a formula cannot be typeset. `atoms`: see above; it
-- counts only when the mode is display. Returns the inlines, whether a space after them has to be a no-break one, and whether
-- the inlines took in everything that followed (display).
local function typeset_or_warn(record, shown, atoms)
  if not TYPESET or not record.found then return nil end
  if TYPESET ~= "display" then atoms = nil end
  LINE_STYLE = record.styles
  local ok, pieces, glue = pcall(typeset_record, record, DEFAULT_FMT, atoms)
  LINE_STYLE = nil
  if ok then return pieces, glue, atoms ~= nil and pieces ~= nil end
  warn("[pdfmd-lua:calc.lua:calc-typeset] ", shown, "it cannot be typeset: " .. reason_of(pieces), "it is printed as text")
  return nil
end

-- ---------------------------------------------------------------------------------------------------------------------
-- Finding the places in the document

local function raw_format(item)
  local fmt = item.t == "RawInline" and item.format:match("^(%d+%a%a)$") or nil
  if fmt then
    local ok, parsed = pcall(parse_fmt, fmt)
    if ok then return parsed end
  end
  return nil
end

-- a `code`{=} / `code`{=4sf} span at inlines[i]: its text, its format, how many items it uses, the rest of the string
local function span_at(inlines, i)
  local item, following = inlines[i], inlines[i + 1]
  if item.t == "Code" and following and following.t == "Str" and following.text:sub(1, 3) == "{=}" then
    return item.text, nil, 2, following.text:sub(4)
  end
  if item.t == "RawInline" and item.format == "calc" then return item.text, nil, 1, "" end      -- `code`{=calc}
  if item.t == "RawInline" then
    local fmt = raw_format(item)
    if fmt then return item.text, fmt, 1, "" end
  end
  return nil
end

local function process_inlines(inlines)
  local out, changed, i = pandoc.Inlines({}), false, 1
  while i <= #inlines do
    local text, fmt, used, rest = span_at(inlines, i)
    if text then
      changed = true
      if pass == 1 then
        register(text, fmt)
        out:insert(inlines[i]); if used == 2 then out:insert(inlines[i + 1]) end
      else
        local record, problem = fetch(text)
        local ok, result
        if record then ok, result = pcall(render, record, DEFAULT_FMT) else ok, result = false, problem end
        local pieces, glue
        if ok and record.found then pieces, glue = typeset_or_warn(record, "`" .. text .. "`{=}") end
        if ok and pieces then
          for _, piece in ipairs(pieces) do out:insert(piece) end
          if rest ~= "" then
            out:insert(pandoc.Str(rest))
          elseif glue and inlines[i + used] and inlines[i + used].t == "Space" then
            out:insert(pandoc.Str(NBSP)); used = used + 1                    -- a value and its unit stay on one line
          end
        elseif ok then
          if result ~= "" then out:insert(pandoc.Str(result .. rest)) elseif rest ~= "" then out:insert(pandoc.Str(rest)) end
        else
          warn("[pdfmd-lua:calc.lua:calc-inline] ", "`" .. text .. "`{=" .. (fmt and (fmt.n .. fmt.kind) or "") .. "}", reason_of(result), "the code is kept")
          out:insert(inlines[i].t == "Code" and inlines[i] or pandoc.Code(text))     -- a RawInline of format 2dp would vanish
          if rest ~= "" then out:insert(pandoc.Str(rest)) end
        end
      end
      i = i + used
    else
      out:insert(inlines[i])
      i = i + 1
    end
  end
  if pass == 2 and changed then return out end
end

local function calculation_marker(text)
  if text:find("{ans", 1, true) then return "ans" end
  if text:find("{subs", 1, true) or text:find("{nosubs", 1, true) or text:find("{exp}", 1, true) then return "subs" end
end

local function has_style_marker(text)
  return text:find("{upright:", 1, true) or text:find("{italic:", 1, true)
end

local function has_marker(item)
  return item.t == "Str" and (calculation_marker(item.text) or has_style_marker(item.text))
end

-- Style markers after formatted units still apply to the calculation. Collect them without flattening the units.
local function styled_tail(items, first, last)
  local tail, markers = pandoc.Inlines({}), {}
  for index = first, last do
    local item = items[index]
    if item.t == "Str" then
      local clean = item.text:gsub(STYLE_MARKER, function(word, list)
        if word ~= "upright" and word ~= "italic" then return nil end
        markers[#markers + 1] = "{" .. word .. ":" .. list .. "}"
        return ""
      end)
      if clean ~= item.text then
        if clean == "" then
          if tail[#tail] and tail[#tail].t == "Space" then tail:remove(#tail) end
          item = nil
        else
          item = pandoc.Str(clean)
        end
      end
    end
    if item then tail:insert(item) end
  end
  return tail, table.concat(markers)
end

-- A constant assignment in a `::: calc` div (3.35.53): a line with no {ans} that reads `NAME = EXPRESSION UNIT` or
-- `NAME <- EXPRESSION UNIT`, the name alone before the sign. The expression is the longest run of words that reads as one; the
-- rest (a unit such as `g/mol`) must start with a letter or a non-ASCII character and stays text. `=` stores the name and the line
-- prints as written, with no second `= value`; `<-` stores and the line is not printed. An `=` line has to start with a digit, a
-- point, a sign or a parenthesis, so that a sentence such as `Result = good` stays prose; a `<-` is never prose. Returns
-- {text = "NAME = EXPRESSION" (what is registered), hidden = whether the line is not printed} or nil.
local function assignment_line(items, a, b)
  local parts, stop = {}, nil
  for index = a, b do
    local item = items[index]
    if item.t == "Str" then
      if calculation_marker(item.text) or has_style_marker(item.text) then return nil end
      parts[#parts + 1] = item.text
    elseif item.t == "Space" then
      parts[#parts + 1] = " "
    elseif item.t == "Code" then
      return nil                                       -- a `{=}` span on the line keeps the line for the span reader
    else
      stop = index
      break
    end
  end
  local text = table.concat(parts)
  if stop and text:sub(-1) ~= " " then return nil end   -- `2*3 + 4*5`: Pandoc read emphasis, so the expression is unclear
  local name, operator, rest = text:match("^%s*([%a_][%w_]*)%s*(<%-)%s*(.-)%s*$")
  if not name then name, operator, rest = text:match("^%s*([%a_][%w_]*)%s*(=)%s*(.-)%s*$") end
  if not name or rest == "" or rest:sub(1, 1) == "=" then return nil end
  if operator == "=" and not rest:match("^[%d%.%(%+%-]") then return nil end
  local ends = {#rest}
  for at in rest:gmatch("()%s+%S") do table.insert(ends, 2, at - 1) end     -- longest first
  for _, last in ipairs(ends) do
    local candidate = trim(rest:sub(1, last))
    local remainder = trim(rest:sub(last + 1))
    if candidate ~= "" and (remainder == "" or remainder:match("^[%a\128-\255]")) and parses(candidate)
        and not candidate:find("[=<]") then
      if stop and remainder ~= "" then return nil end
      return {text = name .. " " .. operator .. " " .. candidate, hidden = operator == "<-"}
    end
  end
  return nil
end

-- 3.35.55: an assignment line (`V = 30 mL`, `V <- 30`) that gives a name the document already defined, with another
-- value, is `calc-redefine`. A use sees the nearest definition above it, so the old value stays in force for the text
-- between the two lines. The constants file only supplies defaults and is not counted; the same value again (the same
-- expression, or another one that comes to the same number) is silent. Units are text, not compared.
local function warn_redefined(assign, statement)
  local name = statement.names[1]
  local before
  for _, other in ipairs(NAMED[name] or {}) do
    if other.id < statement.id and other.id > CONSTANTS_END and not other.below then before = other end
  end
  if not before then return end
  local ok, old = pcall(value_of, before)
  local new = value_of(statement)
  local same
  if ok then same = old == new else same = trim(before.expr or "") == trim(statement.expr) end
  if same then return end
  local was = ok and show(old, before.fmt or DEFAULT_FMT) or before.expr
  io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:calc.lua:calc-redefine] " or "",
    "WARN  calc-redefine: line `", assign.text, "` gives ", name, " a new value (", show(new, statement.fmt or DEFAULT_FMT),
    "; it was ", was, " above). A use sees the nearest definition above it; give one of them another name if both are meant.\n")
end

-- one line (items a..b) of a ::: calc paragraph. The line's own {ans} come first (the text through the calculation has to be
-- plain; what follows may hold anything: a unit, \ce{Ca^2+}, math), then the `code`{=} spans of the line, so that
-- everything is registered in the order it is read. Returns the new items of the line, or nil when nothing changed.
local function process_line(items, a, b)
  local last, calc_last, formatted, holders = nil, nil, nil, false
  for index = a, b do
    local item = items[index]
    if item.t == "Str" then
      local marker = calculation_marker(item.text)
      if marker then
        calc_last, last = index, index
        holders = holders or marker == "ans"
      elseif has_style_marker(item.text) then
        last = index
      end
    elseif item.t ~= "Space" and item.t ~= "Code" then
      formatted = formatted or index
    end
  end
  if not last then                                   -- no {ans}, {subs} or style marker: maybe `M_Ca = 40.078 g/mol` or `x <- 2 * 3`
    local assign = assignment_line(items, a, b)
    if assign then
      if pass == 1 then register(assign.text, nil); return nil end
      local record, problem = fetch(assign.text)
      local ok, reason = false, problem
      if record then ok, reason = pcall(value_of, record.statements[1]) end
      if not ok then
        warn("[pdfmd-lua:calc.lua:calc-line] ", "line `" .. assign.text .. "`", reason_of(reason), "the line is left as written")
        return nil
      end
      warn_redefined(assign, record.statements[1])
      if assign.hidden then return pandoc.Inlines({}), true end         -- stored, and the line is not printed
      return nil                                                          -- stored, and the line prints as written
    end
  end
  local changed, line = false, nil
  if holders then
    local tail, tail_start, tail_end, trailing_styles = items, last + 1, b
    if formatted and calc_last < formatted and formatted < last then
      last = calc_last
      tail, trailing_styles = styled_tail(items, last + 1, b)
      tail_start, tail_end = 1, #tail
    end
    local parts, offsets, plain, length = {}, {}, true, 0
    for index = a, last do
      local item = items[index]
      local piece
      if item.t == "Str" or item.t == "Code" then piece = item.text elseif item.t == "Space" then piece = " " else plain = false end
      if piece then
        offsets[index] = {length + 1, length + #piece}
        parts[#parts + 1] = piece
        length = length + #piece
      end
    end
    local text = table.concat(parts)
    if not plain then
      if pass == 2 then warn("[pdfmd-lua:calc.lua:calc-answer-format] ", "line `" .. trim(text) .. "`", "it holds formatting, a link or math before its last {ans}", "the line is left as written") end
    elseif pass == 1 then
      register(text, nil, trailing_styles)
    else
      local record, problem = fetch(text)
      local ok, edits = false, problem
      if record then ok, edits = pcall(edits_of, record, DEFAULT_FMT) end
      if ok and record.removed[1] then edits = to_original(record, edits) end            -- {upright:..} / {italic:..} were taken out
      if not ok then
        warn("[pdfmd-lua:calc.lua:calc-line] ", "line `" .. trim(text) .. "`", reason_of(edits), "the line is left as written")
      else
        local per_item, marker_items = {}, {}
        local pieces, glue, absorbed
        if TYPESET and record.found then              -- typeset: the whole text up to the last marker is replaced
          local flat = true
          for index = a, last do if items[index].t == "Code" then flat = false end end
          if flat then
            local atoms = TYPESET == "display" and after_atoms(tail, tail_start, tail_end) or nil
            pieces, glue, absorbed = typeset_or_warn(record, "line `" .. trim(text) .. "`", atoms)
          end
        end
        if pieces then
          per_item = nil
          line = pandoc.Inlines({})
          for _, piece in ipairs(pieces) do line:insert(piece) end
          local index = absorbed and tail_end + 1 or tail_start
          if glue and index <= tail_end and tail[index].t == "Space" then line:insert(pandoc.Str(NBSP)); index = index + 1 end
          for position = index, tail_end do line:insert(tail[position]) end
          changed = true
        else
          for _, edit in ipairs(edits) do
            local home
            for index, offset in pairs(offsets) do
              if items[index].t == "Str" and offset[1] <= edit.s and edit.e <= offset[2] then home = index end
            end
            if not home then
              warn("[pdfmd-lua:calc.lua:calc-marker-split] ", "line `" .. trim(text) .. "`", "a {...} marker is split by formatting", "the line is left as written")
              per_item = nil
              break
            end
            per_item[home] = per_item[home] or {}
            table.insert(per_item[home], {s = edit.s - offsets[home][1] + 1, e = edit.e - offsets[home][1] + 1, text = edit.text})
            if edit.marker then marker_items[home] = true end
          end
        end
        if per_item then
          line = pandoc.Inlines({})
          for index = a, last do line:insert(items[index]) end
          for index = tail_start, tail_end do line:insert(tail[index]) end
          for index, list in pairs(per_item) do
            line[index - a + 1] = pandoc.Str(splice(items[index].text, list))
          end
          for position = #line, 1, -1 do                 -- a {upright:..} taken out leaves no empty word and no doubled space
            if marker_items[position + a - 1] and line[position].text == "" then
              local other = line[position - 1] and line[position - 1].t == "Space" and position - 1 or (line[position + 1] and line[position + 1].t == "Space" and position + 1)
              line:remove(position)
              if other then line:remove(other < position and other or other - 1) end
            end
          end
          changed = true
        end
      end
    end
  end
  if not line then
    line = pandoc.Inlines({})
    for index = a, b do line:insert(items[index]) end
  end
  local spans = process_inlines(line)
  if spans then line, changed = spans, true end
  if changed then return line end
end

local function open_style_marker(text)
  return text:find("{upright:[^}]*$") or text:find("{italic:[^}]*$")
end

-- Keep a complete style marker in one Str so both passes see its whole text and the edit can remove it.
-- Only plain text and spaces on the same line can occur inside the marker.
local function join_style_markers(inlines)
  local items = pandoc.Inlines({})
  local index = 1
  while index <= #inlines do
    local item = inlines[index]
    if item.t == "Str" and open_style_marker(item.text) then
      local parts, last = {item.text}, index
      for following = index + 1, #inlines do
        local piece = inlines[following]
        if piece.t ~= "Str" and piece.t ~= "Space" then break end
        parts[#parts + 1] = piece.t == "Space" and " " or piece.text
        if piece.t == "Str" and piece.text:find("}", 1, true) then
          last = following
          if not open_style_marker(piece.text) then break end
        end
      end
      if last > index then
        item = pandoc.Str(table.concat(parts, "", 1, last - index + 1))
        index = last
      end
    end
    items:insert(item)
    index = index + 1
  end
  return items
end

local function process_paragraph(inlines)
  local items = join_style_markers(inlines)
  local out, changed, first = pandoc.Inlines({}), false, 1
  for index = 1, #items + 1 do
    local item = items[index]
    if index == #items + 1 or item.t == "SoftBreak" or item.t == "LineBreak" then
      local skipped = false
      if index > first then
        local line, hidden = process_line(items, first, index - 1)
        if hidden then
          changed, skipped = true, true
          if not item and #out > 0 and (out[#out].t == "SoftBreak" or out[#out].t == "LineBreak") then out:remove(#out) end
        elseif line then
          changed = true
          for _, piece in ipairs(line) do out:insert(piece) end
        else
          for position = first, index - 1 do out:insert(items[position]) end
        end
      end
      if item and not skipped then out:insert(item) end
      first = index + 1
    end
  end
  if changed then return out end
end

-- ---------------------------------------------------------------------------------------------------------------------
-- Blocks of statements (3.30.11). The lines of a ```{=calc} block, of a `::: {.calc .hide}` div and of the constants file
-- are statements like the text of a `{=}` span: `t = 2.101` stores a name and prints nothing, `x = a * b = {ans}` prints.

local function normal(text) return trim((text:gsub("%s+", " "))) end

-- the statements of a block's text: one per line; a # starts a comment (a whole line, or the end of one: `M = 24.3 # g/mol`),
-- and a line left empty is skipped
local function block_lines(text)
  local lines = {}
  for line in (text .. "\n"):gmatch("(.-)\r?\n") do
    line = trim((line:gsub("#.*$", "")))
    if line ~= "" then lines[#lines + 1] = line end
  end
  return lines
end

-- pass 1: register each line (returns nothing); pass 2: the paragraphs to print, none for a hidden block
local function statement_block(lines, hidden, default)
  local out = pandoc.Blocks({})
  for _, line in ipairs(lines) do
    if pass == 1 then
      register(line, default)
    else
      local record, problem = fetch(line)
      local ok, result
      if record then ok, result = pcall(render, record, DEFAULT_FMT) else ok, result = false, problem end
      if ok then
        if result ~= "" and not hidden then
          local pieces = record.found and typeset_or_warn(record, "`" .. line .. "`", {}) or nil
          out:insert(pandoc.Para(pieces or {pandoc.Str(result)}))
        end
      else
        warn("[pdfmd-lua:calc.lua:calc-block] ", "`" .. line .. "`", reason_of(result), hidden and "the line is ignored" or "the line is kept")
        if not hidden then out:insert(pandoc.Para({pandoc.Code(line)})) end
      end
    end
  end
  if pass == 2 then return out end
end

local function raw_block(block)
  if block.format ~= "calc" then return nil end
  local out = statement_block(block_lines(block.text), false)
  return out
end

-- GFM keeps the raw fence's spelling as its code language, including the braces. Unlike Markdown's empty-format
-- paragraph, this AST node still holds the original line breaks, so neither spelling needs a source-file lookup.
local function code_block(block)
  if #block.classes ~= 1 or (block.classes[1] ~= "{=calc}" and block.classes[1] ~= "{=}") then return nil end
  return statement_block(block_lines(block.text), false)
end

-- ```{=} is no block for Pandoc (an empty raw format): the fence becomes a paragraph holding one code span whose line
-- breaks are gone. The lines are read again from the source file(s) Pandoc was given, matched by their text, so
-- ```{=} works as ```{=calc} does. (A document read from standard input has no file to read: write ```{=calc}.)
local FENCES
local fence_cursor = 1

local function source_fences()
  if FENCES then return FENCES end
  FENCES = {}
  local files = PANDOC_STATE and PANDOC_STATE.input_files or {}
  for _, name in ipairs(files) do
    local handle = name ~= "-" and io.open(name, "r") or nil
    if handle then
      local text = handle:read("a")
      handle:close()
      local opener, info, body
      for line in (text .. "\n"):gmatch("(.-)\r?\n") do
        if not opener then
          local marks, rest = line:match("^%s*(`+)(.*)$")
          if not marks then marks, rest = line:match("^%s*(~+)(.*)$") end
          if marks and #marks >= 3 and not (marks:sub(1, 1) == "`" and rest:find("`", 1, true)) then
            opener, info, body = marks, trim(rest), {}
          end
        else
          local closing = line:match("^%s*([`~]+)%s*$")
          if closing and closing:sub(1, 1) == opener:sub(1, 1) and #closing >= #opener then
            if info == "{=}" then FENCES[#FENCES + 1] = {key = normal(table.concat(body, " ")), lines = body} end
            opener = nil
          else
            body[#body + 1] = line
          end
        end
      end
    end
  end
  return FENCES
end

-- a paragraph that is a misread ```{=} fence: (true, blocks) (blocks only in pass 2), or false for any other paragraph
local function fence_block(block)
  if #block.content ~= 1 or block.content[1].t ~= "Code" then return false end
  local code = block.content[1].text
  if code:sub(1, 3) ~= "{=}" then return false end
  local wanted, fences, found = normal(code:sub(4)), source_fences(), nil
  for index = fence_cursor, #fences do
    if fences[index].key == wanted then found = fences[index]; fence_cursor = index + 1; break end
  end
  if not found then
    if pass == 2 then
      warn("[pdfmd-lua:calc.lua:calc-source] ", "a ```{=} block", "its lines could not be found in the source", "write ```{=calc}; the block is kept as text")
    end
    return false
  end
  local lines = block_lines(table.concat(found.lines, "\n"))
  return true, statement_block(lines, false)
end

local function fence_handler(block)
  local handled, out = fence_block(block)
  if handled and pass == 2 then return out end
end

-- the statements of a hidden div's paragraph: one per line of plain text
local function hidden_paragraph(block)
  local handled = fence_block(block)
  if handled then return pass == 2 and pandoc.Blocks({}) or nil end
  local lines, current, plain = {}, {}, true
  for _, item in ipairs(block.content) do
    if item.t == "SoftBreak" or item.t == "LineBreak" then
      lines[#lines + 1] = table.concat(current); current = {}
    elseif item.t == "Str" or item.t == "Code" then current[#current + 1] = item.text
    elseif item.t == "Space" then current[#current + 1] = " "
    else plain = false; current[#current + 1] = "" end
  end
  lines[#lines + 1] = table.concat(current)
  if not plain then
    if pass == 2 then warn("[pdfmd-lua:calc.lua:calc-hidden-rich] ", "a hidden calc block", "a line holds formatting, a link or math", "that paragraph is ignored") end
  else
    statement_block(block_lines(table.concat(lines, "\n")), true)
  end
  if pass == 2 then return pandoc.Blocks({}) end
end

local function paragraph(block)
  local handled, replacement = fence_block(block)
  if handled then return (pass == 2 and replacement or block), false end
  local out = process_paragraph(block.content)
  if out and #out == 0 then return pandoc.Blocks({}), false end         -- every line was a hidden `x <- ...`
  if out then block.content = out end
  return block, false                                  -- its inlines are done: the document-wide walk must not read them again
end

local calc_div

local function inner_div(div)
  if div.classes:includes("calc") then return calc_div(div), false end
end

-- Writers pdfmd_lua/indent.lua can set a paragraph indent for (it runs after this filter). Elsewhere the attribute would
-- only show up in the output (Markdown) or print a NOTE (Word), so it is not added.
local INDENTS = {latex = true, beamer = true, typst = true, html = true, html4 = true, html5 = true, epub = true,
  epub2 = true, epub3 = true, revealjs = true, slidy = true, slideous = true, s5 = true, dzslides = true,
  chunkedhtml = true}

-- Whether a calc div's first-line indent is pdfmd's to set: a writer indent.lua serves, and a div that says nothing about
-- the indent itself (no `indent=`, no `.indent` / `.noindent` class).
local function indent_is_ours(div)
  if not NOINDENT or not INDENTS[FORMAT:lower():gsub("[+-].*$", "")] or div.attributes.indent ~= nil then return false end
  for _, class in ipairs(div.classes) do
    if class == "indent" or class == "noindent" then return false end
  end
  return true
end

-- The attributes of the finished div. With `calc: {noindent: true}` (3.30.9) a calc div carries no first-line indent at
-- all: it becomes `indent=false` for indent.lua. With `lines` (3.33.18, the default) the div keeps the document's indent
-- and its calculation lines lose theirs (lines_without_indent).
local function attributes_of(div, classes)
  local attributes = {}
  for key, value in pairs(div.attributes) do attributes[key] = value end
  if NOINDENT == "all" and indent_is_ours(div) then attributes.indent = "false" end
  return attributes
end

-- `calc: {noindent: lines}` (3.33.18, the default): each paragraph of the div that holds a calculation line (a `{ans}`,
-- `{subs}`, `{upright:..}` marker) goes into a div of its own with `indent=false`, and a paragraph of prose keeps the
-- document's indent. Only the div's own paragraphs: one inside a nested `::: indent` / `::: noindent` div follows that div.
local function lines_without_indent(div)
  if NOINDENT ~= "lines" or not indent_is_ours(div) then return div.content end
  local blocks = pandoc.Blocks({})
  for _, block in ipairs(div.content) do
    local calculation = false
    if block.t == "Para" or block.t == "Plain" then
      for _, item in ipairs(block.content) do
        if has_marker(item) then calculation = true; break end
      end
      if not calculation then                                   -- a constant assignment is a calculation line too
        local first = 1
        for index = 1, #block.content + 1 do
          local item = block.content[index]
          if not item or item.t == "SoftBreak" or item.t == "LineBreak" then
            if index > first and assignment_line(block.content, first, index - 1) then calculation = true; break end
            first = index + 1
          end
        end
      end
    end
    blocks:insert(calculation and pandoc.Div({block}, pandoc.Attr("", {}, {indent = "false"})) or block)
  end
  return blocks
end

-- Room above and below a finished calc div and, with `calc: {align: center}`, centred lines (3.30.14). Written for the writers
-- that have a vertical space and an alignment of their own; Markdown, Word and the plain writers get the content as it is.
local FRAMES = {latex = "latex", beamer = "latex", typst = "typst", html = "html", html4 = "html", html5 = "html", epub = "html",
  epub2 = "html", epub3 = "html", revealjs = "html", slidy = "html", slideous = "html", s5 = "html", dzslides = "html",
  chunkedhtml = "html"}

local function framed(blocks)
  local kind = FRAMES[FORMAT:lower():gsub("[+-].*$", "")]
  if not kind or (not SPACE and not CENTER) then return blocks end
  local out = pandoc.Blocks({})
  if kind == "html" then
    local style = ""
    if SPACE then style = "padding-top: " .. SPACE .. "; padding-bottom: " .. SPACE .. ";" end
    if CENTER then style = style .. (style ~= "" and " " or "") .. "text-align: center;" end
    out:insert(pandoc.Div(blocks, pandoc.Attr("", {}, {style = style})))
  elseif kind == "latex" then
    if SPACE then out:insert(pandoc.RawBlock("latex", "\\par\\addvspace{" .. SPACE .. "}")) end
    if CENTER then out:insert(pandoc.RawBlock("latex", "\\begingroup\\centering")) end
    out:extend(blocks)
    if CENTER then out:insert(pandoc.RawBlock("latex", "\\par\\endgroup")) end
    if SPACE then out:insert(pandoc.RawBlock("latex", "\\par\\addvspace{" .. SPACE .. "}")) end
  else
    if SPACE then out:insert(pandoc.RawBlock("typst", "#v(" .. SPACE .. ", weak: true)")) end
    if CENTER then out:insert(pandoc.RawBlock("typst", "#align(center)[")) end
    out:extend(blocks)
    if CENTER then out:insert(pandoc.RawBlock("typst", "]")) end
    if SPACE then out:insert(pandoc.RawBlock("typst", "#v(" .. SPACE .. ", weak: true)")) end
  end
  return out
end

-- A table of the document's names (3.30.20): `::: {.calc-table names="t*, V" labels="..." head="Symbol; Value" caption="..."}`
-- lists each name with its value in the digits it was defined with (`digits="3dp"` overrides). The names are the text of the
-- div (`::: calc-table`, a line `t# tinf`, `:::`; a caption is a line `Table: Student's t` or, after a blank line, `: Student's t`)
-- or `names="..."`: names and patterns (`*` any run of characters, `?` one
-- character, `#` a run of digits), separated by commas or spaces; a pattern lists its names in natural order
-- (t2 before t10), a plain name where it is written. `labels` replaces the name in the first column, one label per row
-- separated by `;`, or `name=label` for the rows named (Markdown, so `$t_{1}$` works). Every name counts as defined at the place of the div, the way a span there
-- sees it. The div's identifier, other classes and attributes go to the table, so `{#tbl:t .calc-table ...}` can be cited.
local TABLE_HORIZON = {}                                 -- pass 1: the n-th calc-table -> the statements defined above it
local table_count = 0

local function natural_less(a, b)
  local i, j = 1, 1
  while i <= #a and j <= #b do
    local da, db = a:match("^%d+", i), b:match("^%d+", j)
    if da and db then
      local na, nb = tonumber(da), tonumber(db)
      if na ~= nb then return na < nb end
      i, j = i + #da, j + #db
    else
      local ca, cb = a:sub(i, i), b:sub(j, j)
      if ca ~= cb then return ca < cb end
      i, j = i + 1, j + 1
    end
  end
  return (#a - i) < (#b - j)
end

local function table_warning(reason, kept)
  io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:calc.lua:calc-table] " or "", string.format("WARN  calc-table: %s; %s\n", reason, kept))
end

local TABLE_OWN = {names = true, labels = true, head = true, caption = true, digits = true}

-- the names a `names=` attribute stands for, in the order of the table
local function table_names(spec)
  local out, seen = {}, {}
  for word in spec:gmatch("[^,%s]+") do
    if word:find("[*?#]") then
      if not word:match("^[%w_*?#]+$") then
        table_warning("'" .. word .. "' is not a name pattern", "it is skipped")
      else
        local pattern = "^" .. word:gsub("[%^%$%(%)%%%.%[%]%+%-]", "%%%0"):gsub("%*", ".*"):gsub("%?", "."):gsub("#", "%%d+") .. "$"
        local found = {}
        for name in pairs(NAMED) do
          if name:match(pattern) and not seen[name] then found[#found + 1] = name end
        end
        table.sort(found, natural_less)
        if #found == 0 then table_warning("no name matches '" .. word .. "'", "nothing is listed for it") end
        for _, name in ipairs(found) do seen[name] = true; out[#out + 1] = name end
      end
    elseif not is_identifier(word) then
      table_warning("'" .. word .. "' is not a name", "it is skipped")
    elseif not NAMED[word] then
      table_warning("'" .. word .. "' is not defined", "it is skipped")
    elseif not seen[word] then
      seen[word] = true; out[#out + 1] = word
    end
  end
  return out
end

local function table_cell(text) return (text:gsub("|", "\\|"):gsub("\n", " ")) end

-- the text of a div's paragraphs as it was written (a `*` pattern may have been read as emphasis)
local function source_of(inlines)
  local out = {}
  for _, item in ipairs(inlines) do
    if item.t == "Str" then out[#out + 1] = item.text
    elseif item.t == "Space" or item.t == "SoftBreak" or item.t == "LineBreak" then out[#out + 1] = " "
    elseif item.t == "Emph" then out[#out + 1] = "*" .. source_of(item.content) .. "*"
    elseif item.t == "Strong" then out[#out + 1] = "**" .. source_of(item.content) .. "**"
    elseif item.t == "Code" then out[#out + 1] = item.text end
  end
  return table.concat(out)
end

local function table_of(div, horizon)
  local spec = div.attributes.names
  local written, caption_inlines = {}, nil               -- the text of the div: the names, and a caption (`Table: ...` or `: ...`)
  for _, block in ipairs(div.content) do
    if block.t == "Para" or block.t == "Plain" then
      local first, rest = block.content[1], nil
      if first and first.t == "Str" and first.text == "Table:" then
        rest = pandoc.List(block.content); rest:remove(1)
        if rest[1] and rest[1].t == "Space" then rest:remove(1) end
        caption_inlines = rest
      else
        written[#written + 1] = source_of(block.content)
      end
    elseif block.t == "DefinitionList" and block.content[1] then     -- a line of names, a blank line, `: caption`
      written[#written + 1] = source_of(block.content[1][1])
      local definition = block.content[1][2][1]
      if definition and definition[1] and definition[1].content then caption_inlines = definition[1].content end
    end
  end
  if not spec or trim(spec) == "" then spec = table.concat(written, " ") end
  if trim(spec) == "" then
    table_warning("the div has no names", "write the names in it (::: calc-table, then t# tinf, then :::); its place shows the code")
    return pandoc.Para({pandoc.Code("calc-table: no names")})
  end
  local names = table_names(spec)
  if #names == 0 then return pandoc.Para({pandoc.Code("calc-table names=\"" .. spec .. "\": no name found")}) end
  local fmt = nil
  if div.attributes.digits then
    local ok, parsed = pcall(parse_fmt, div.attributes.digits)
    if ok then fmt = parsed else table_warning("digits=\"" .. div.attributes.digits .. "\" is not a format", "the digits of each name are used") end
  end
  local labels, keyed = {}, {}                         -- `labels="t1=$t_1$; V=Volume"` by name, or one per row in order
  if div.attributes.labels then
    for label in (div.attributes.labels .. ";"):gmatch("([^;]*);") do
      local name, text = label:match("^%s*([%a_][%w_]*)%s*=(.*)$")
      if name and NAMED[name] then keyed[name] = trim(text) else labels[#labels + 1] = trim(label) end
    end
  end
  local head = {"Name", "Value"}
  local none = false
  if div.attributes.head then
    if div.attributes.head:lower() == "none" then none = true
    else
      local first, second = div.attributes.head:match("^([^;]*);(.*)$")
      if first then head = {trim(first), trim(second)} else head = {trim(div.attributes.head), "Value"} end
    end
  end
  local lines = {"| " .. (none and " " or table_cell(head[1])) .. " | " .. (none and " " or table_cell(head[2])) .. " |", "| :--- | ---: |"}
  for index, name in ipairs(names) do
    local source = resolve(name, horizon)
    local ok, value = pcall(value_of, source)
    local shown
    if ok then
      shown = show(value, fmt or source.fmt or DEFAULT_FMT)
    else
      table_warning(reason_of(value), "the value of '" .. name .. "' is shown as ?")
      shown = "?"
    end
    local label = keyed[name] or labels[index]
    lines[#lines + 1] = "| " .. table_cell(label and label ~= "" and label or (name:gsub("([_*])", "\\%1"))) .. " | " .. shown .. " |"
  end
  local parsed = pandoc.read(table.concat(lines, "\n") .. "\n\n", "markdown")
  for _, block in ipairs(parsed.blocks) do
    if block.t == "Table" then
      local classes, attributes = {}, {}
      for _, class in ipairs(div.classes) do if class ~= "calc-table" then classes[#classes + 1] = class end end
      for key, value in pairs(div.attributes) do if not TABLE_OWN[key] then attributes[#attributes + 1] = {key, value} end end
      if div.identifier ~= "" or #classes > 0 or #attributes > 0 then
        block.attr = pandoc.Attr(div.identifier, classes, attributes)
      end
      local caption = div.attributes.caption
      if caption and trim(caption) ~= "" then
        local inlines = pandoc.read(caption, "markdown").blocks[1]
        if inlines and inlines.content then caption_inlines = inlines.content end
      end
      if caption_inlines and #caption_inlines > 0 then block.caption = pandoc.Caption({pandoc.Plain(caption_inlines)}) end
      return block
    end
  end
  return nil
end

local function calc_table_div(div)
  if not div.classes:includes("calc-table") then return nil end
  table_count = table_count + 1
  if pass == 1 then
    TABLE_HORIZON[table_count] = #STATEMENTS + 1
    return nil
  end
  local block = table_of(div, TABLE_HORIZON[table_count] or (#STATEMENTS + 1))
  if block then return block, false end
  return nil
end

-- `::: {.calc-table t*}` is not a div for Pandoc (braces take .class, #id and key=value only): say so instead of printing it
-- a paragraph that is only `pdfmd-calc-mark-in` or `pdfmd-calc-mark-out` (see dump_halves): where a part pdfmd builds begins and ends
local function mark_of(block)
  if block.t ~= "Para" or #block.content ~= 1 or block.content[1].t ~= "Str" then return false end
  local slot = block.content[1].text:match("^pdfmd%-calc%-context%-(%d+)$")
  if slot then
    for _, record in ipairs(CONTEXTS[slot] or {}) do
      statement_block({record.text}, true, record.default and parse_fmt(record.default) or nil)
    end
    return true
  end
  local which = block.content[1].text:match("^pdfmd%-calc%-mark%-(%a+)$")
  if which ~= "in" and which ~= "out" and which ~= "base" then return false end
  if pass == 1 then
    BUILT_NOW = which ~= "out"
    if which == "in" then
      BUILT_SLOT = BUILT_SLOT + 1
      LAST_IN = #STATEMENTS
    elseif which == "out" then
      LAST_OUT = #STATEMENTS
    end
  end
  return true
end

local function misspelt_table(block)
  if pass ~= 2 then return nil end
  local text = pandoc.utils.stringify(block)
  if text:match("^:::%s*{%s*%.calc%-table[^=}]*}") then
    table_warning("'" .. text:match("^(:::[^\n]*)") .. "' is not a div (Pandoc takes only .class, #id and key=value in braces)",
      "write ::: {.calc-table names=\"t*\"}; the text is kept")
  end
  return nil
end

-- A part built alone (3.30.19). pdfmd evaluates the parts before it first, with this filter and `-V pdfmd-calc-dump=FILE`: the
-- file lists every name with the value of its last definition (full precision, so later arithmetic is exact) and its digits;
-- the real pass reads it back with `-M pdfmd-calc-seed=FILE` as definitions that stand above everything in the document.
local function number_text(x)
  if x ~= x then return "nan" end
  if x == math.huge then return "inf" end
  if x == -math.huge then return "-inf" end
  return string.format("%.17g", x)
end

local function number_from(text)
  if text == "nan" then return 0 / 0 end
  if text == "inf" then return math.huge end
  if text == "-inf" then return -math.huge end
  local x = tonumber(text)
  return x and x + 0.0 or nil
end

local function load_seed(path, below)
  local file = io.open(path, "r")
  if not file then return end
  for line in file:lines() do
    local name, value, spec = line:match("^([%a_][%w_]*)\t(%S+)\t?(%S*)$")
    local x = value and number_from(value)
    if name and x then
      local fmt = nil
      if spec ~= "" then
        local ok, parsed = pcall(parse_fmt, spec)
        if ok then fmt = parsed end
      end
      local statement = {names = {name}, expr = name, value = x, fmt = fmt, below = below}
      STATEMENTS[#STATEMENTS + 1] = statement
      statement.id = #STATEMENTS
      NAMED[name] = NAMED[name] or {}
      table.insert(NAMED[name], statement)
    end
  end
  file:close()
end

local function dump_names(path)
  local names = {}
  for name in pairs(NAMED) do names[#names + 1] = name end
  table.sort(names)
  local file = io.open(path, "w")
  if not file then return end
  for _, name in ipairs(names) do
    local list = NAMED[name]
    local statement = list[#list]
    if statement.below then statement = list[#list - 1] end         -- a definition of a later part is not the end state of this one
    local ok, value = false, nil
    if statement and not statement.below then ok, value = pcall(value_of, statement) end
    if ok and type(value) == "number" then
      local fmt = statement.fmt
      file:write(name, "\t", number_text(value), "\t", fmt and (fmt.n .. fmt.kind) or "", "\n")
    end
  end
  file:close()
end

-- The whole-document scan keeps summary values in A/B records. Only B values are loaded by new partial builds:
-- they retain the first-definition-below rule. Its JSON companion keeps each skipped defining occurrence once,
-- with its original expression and default span format, in the slot before the next selected run. The real build
-- replays these as hidden statements where that run starts; gap definitions cannot move above earlier selections.
local function dump_halves(path, constants_end)
  if not LAST_IN then return end
  local names = {}
  for name in pairs(NAMED) do names[#names + 1] = name end
  table.sort(names)
  local file = io.open(path, "w")
  if not file then return end
  local function write(kind, name, statement)
    local ok, value = pcall(value_of, statement)
    if ok and type(value) == "number" then
      local fmt = statement.fmt
      file:write(kind, "\t", name, "\t", number_text(value), "\t", fmt and (fmt.n .. fmt.kind) or "", "\n")
    end
  end
  for _, name in ipairs(names) do
    local above, below
    for _, statement in ipairs(NAMED[name]) do
      if not statement.built and not statement.below then
        if statement.id <= LAST_IN then above = statement end
        if statement.id > LAST_OUT and not below then below = statement end
      end
    end
    if above then write("A", name, above) end
    if below then write("B", name, below) end
  end
  file:close()
  local contexts = {}
  for _, record in ipairs(OCCURRENCES) do
    if not record.built and record.slot < BUILT_SLOT then
      local defines = false
      for _, statement in ipairs(record.statements or {}) do
        if statement.id > constants_end and #statement.names > 0 then defines = true end
      end
      if defines then
        local key = tostring(record.slot)
        contexts[key] = contexts[key] or {}
        table.insert(contexts[key], {text = record.original,
          default = record.default and (record.default.n .. record.default.kind) or nil})
      end
    end
  end
  file = io.open(path .. ".json", "w")
  if file then file:write(pandoc.json.encode(contexts)); file:close() end
end

-- pdfmd --check (3.30.22): `-V pdfmd-calc-check=FILE` writes what the check reports, after the first pass has read every place of
-- the document (nothing is evaluated for it, and the output of the build is not used). Tab-separated, one record a line, the
-- text of a place with \\, tab and line ends escaped:
--   U  name  place          a use of a name no span, `::: calc` line, {ans} or constants file defines (one per statement)
--   D  name  place  origin  one definition of a name that has several, in document order; origin is "constants" for a
--                           line of `calc: {constants: file}` (which has no line in the document) and "document" otherwise
local function escape_field(text)
  return (text:gsub("[\\\t\r\n]", {["\\"] = "\\\\", ["\t"] = "\\t", ["\r"] = "\\r", ["\n"] = "\\n"}))
end

local function check_report(path, constants_end)
  local file = io.open(path, "w")
  if not file then return end
  for _, statement in ipairs(STATEMENTS) do
    if not statement.repeat_of and statement.expr and statement.source then
      local ok, tokens = pcall(function() return tokenize(families(statement.expr)) end)
      if ok then
        local seen = {}
        for index, token in ipairs(tokens) do
          if token.kind == "name" and not seen[token.value] then
            local following = tokens[index + 1]
            local call = following and following.kind == "op" and following.value == "("
            if not call and CONSTANTS[token.value] == nil and (SOFT[token.value] or not FUNCTIONS[token.value])
                and not NAMED[token.value] then
              seen[token.value] = true
              file:write("U\t", token.value, "\t", escape_field(statement.source), "\n")
            end
          end
        end
      end
    end
  end
  local names = {}
  for name, list in pairs(NAMED) do
    if #list > 1 then names[#names + 1] = name end
  end
  table.sort(names, function(a, b) return NAMED[a][1].id < NAMED[b][1].id end)
  for _, name in ipairs(names) do
    for _, statement in ipairs(NAMED[name]) do
      if statement.source then
        file:write("D\t", name, "\t", escape_field(statement.source), "\t", statement.id <= constants_end and "constants" or "document", "\n")
      end
    end
  end
  file:close()
end

calc_div = function(div)
  if not div.classes:includes("calc") then return nil end
  if div.classes:includes("hide") or div.classes:includes("hidden") then      -- `::: {.calc .hide}`: statements, nothing printed
    div.content:walk({traverse = "topdown", Para = hidden_paragraph, Plain = hidden_paragraph, RawBlock = raw_block, CodeBlock = code_block})
    if pass == 1 then return div, false end
    return pandoc.Blocks({}), false
  end
  local own = pass == 2 and lines_without_indent(div) or div.content
  local content = own:walk({traverse = "topdown", Para = paragraph, Plain = paragraph, Inlines = process_inlines,
    Div = inner_div, RawBlock = raw_block, CodeBlock = code_block})
  if pass == 1 then return div, false end
  local classes = pandoc.List({})
  for _, class in ipairs(div.classes) do if class ~= "calc" then classes:insert(class) end end
  local attributes = attributes_of(div, classes)
  local extra = false
  for _ in pairs(attributes) do extra = true end
  if div.identifier == "" and #classes == 0 and not extra then return framed(content), false end
  return framed(pandoc.Blocks({pandoc.Div(content, pandoc.Attr(div.identifier, classes, attributes))})), false
end

return {{Pandoc = function(doc)
  local mode = doc.meta["pdfmd-calc-round"]
  mode = mode and pandoc.utils.stringify(mode):lower() or "even"
  if mode == "away" or mode == "even" then ROUND = mode end
  local digits = doc.meta["pdfmd-calc-digits"]
  if digits then
    local ok, parsed = pcall(parse_fmt, pandoc.utils.stringify(digits))
    if ok then DEFAULT_FMT = parsed end
  end
  local subs = doc.meta["pdfmd-calc-subs"]
  AUTO_SUBS = subs ~= nil and pandoc.utils.stringify(subs):lower() == "true"
  local exp, shorten = doc.meta["pdfmd-calc-exp"], doc.meta["pdfmd-calc-shorten"]
  AUTO_EXP = exp ~= nil and pandoc.utils.stringify(exp):lower() == "true"
  SHORTEN = shorten == nil or pandoc.utils.stringify(shorten):lower() ~= "false"
  local arrow = doc.meta["pdfmd-calc-arrow"]
  ARROW = arrow == nil or pandoc.utils.stringify(arrow):lower() ~= "false"
  local typeset = doc.meta["pdfmd-calc-typeset"]
  local writer = FORMAT:lower():gsub("[+-].*$", "")
  typeset = typeset ~= nil and pandoc.utils.stringify(typeset):lower() or ""
  local listed = {}
  for _, style in ipairs({"upright", "italic"}) do
    local list = doc.meta["pdfmd-calc-typeset-" .. style]
    if list ~= nil then
      listed[style] = {}
      for word in pandoc.utils.stringify(list):gmatch("[^,%s]+") do STYLE[word] = style; table.insert(listed[style], word) end
    end
  end
  TYPESET = MATH_WRITERS[writer] == true and ((typeset == "display" and "display") or ((typeset == "true" or typeset == "inline") and "inline")) or false
  for _, style in ipairs({"upright", "italic"}) do
    if listed[style] then warn_greek_style("`calc: {typeset-" .. style .. "}`", listed[style]) end
  end
  local noindent = doc.meta["pdfmd-calc-noindent"]
  noindent = noindent and pandoc.utils.stringify(noindent):lower()
  NOINDENT = (noindent == "lines" and "lines") or (noindent == "true" and "all") or false
  local space = doc.meta["pdfmd-calc-space"]
  space = space and pandoc.utils.stringify(space):lower() or nil
  SPACE = space and space:match("^[%d.]+%a%a$") and space or nil           -- 0.75em, 6pt: nothing else is written into raw output
  local align = doc.meta["pdfmd-calc-align"]
  CENTER = align ~= nil and pandoc.utils.stringify(align):lower() == "center"
  local constants = doc.meta["pdfmd-calc-constants"]
  local constant_lines = constants and block_lines(pandoc.utils.stringify(constants)) or {}
  local seed = PANDOC_WRITER_OPTIONS.variables["pdfmd-calc-seed"]
  seed = seed and tostring(seed) or nil
  if seed and seed:match("%.json$") then
    local file = io.open(seed, "r")
    if file then CONTEXTS = pandoc.json.decode(file:read("a")); file:close() end
  end
  local below = doc.meta["pdfmd-calc-below"]
  below = below and pandoc.utils.stringify(below) or nil
  local constants_end = 0
  for _, which in ipairs({1, 2}) do
    pass, occurrence, fence_cursor, table_count = which, 0, 1, 0
    statement_block(constant_lines, true)                 -- from `calc: {constants: file.csv}`: first in the document
    if which == 1 then constants_end = #STATEMENTS; CONSTANTS_END = constants_end end
    if which == 1 and seed and not seed:match("%.json$") then load_seed(seed) end -- legacy value seeds
    doc = doc:walk({traverse = "topdown", Div = function(div)
        local out, descend = calc_div(div)               -- two results: `x or y` would drop the second (do not walk into the output)
        if out ~= nil then return out, descend end
        return calc_table_div(div)
      end,
      Para = function(block) if mark_of(block) then return which == 2 and pandoc.Blocks({}) or nil end misspelt_table(block); return fence_handler(block) end, RawBlock = raw_block, CodeBlock = code_block,
      Inlines = process_inlines})
    if which == 1 and below then load_seed(below, true) end   -- after everything of this build: only a name nothing above or inside defines comes from here
  end
  if WARNED >= 3 then                                  -- a report with names where numbers belong must not pass unnoticed
    io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:calc.lua:calc-summary] " or "", string.format("WARN  calc: %d places were not evaluated (each is above); the output shows their code or text where the numbers belong\n", WARNED))
  end
  -- Internal output paths come only from CLI writer variables, never document metadata.
  local dump = PANDOC_WRITER_OPTIONS.variables["pdfmd-calc-dump"]
  if dump then dump_names(tostring(dump)) end
  local halves = PANDOC_WRITER_OPTIONS.variables["pdfmd-calc-halves"]
  if halves then dump_halves(tostring(halves), constants_end) end
  local check = PANDOC_WRITER_OPTIONS.variables["pdfmd-calc-check"]
  if check then check_report(tostring(check), constants_end) end
  return doc
end}}
