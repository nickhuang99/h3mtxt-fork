#pragma once

// [roe-patch] Dependent-false helpers for static_assert inside a template body.
//
// MSVC accepts `static_assert(false, "...")` in the discarded branch of an
// `if constexpr` (and in a template body) because it evaluates the assertion only
// when the branch is instantiated. GCC and Clang reject it eagerly at parse time,
// so this repository (which targets MSVC) does not build there.
//
// A *dependent* but always-false expression keeps MSVC's intent ("this fires only
// if an unhandled enumerator is ever instantiated") and is accepted everywhere.
// Two spellings are needed because the template parameter kinds differ:
//   * kDependentFalse<T>     - T is a NON-TYPE parameter (an enumerator);
//   * kDependentFalseType<T> - T is a TYPE parameter.
namespace h3m
{
  namespace Detail_NS
  {
    template<auto>
    inline constexpr bool kDependentFalse = false;

    template<class>
    inline constexpr bool kDependentFalseType = false;
  }
}
