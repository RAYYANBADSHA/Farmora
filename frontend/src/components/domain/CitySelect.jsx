import { useCities } from "../../hooks/useCities";
import FormField from "../ui/FormField";

/** The <option>/<optgroup> list, for use inside any <select>. */
export function CityOptions({ data, emptyLabel }) {
  return (
    <>
      <option value="">{emptyLabel}</option>
      {data &&
        Object.entries(data.provinces).map(([province, cities]) => (
          <optgroup key={province} label={province}>
            {cities.map((city) => (
              <option key={city} value={city}>
                {city}
              </option>
            ))}
          </optgroup>
        ))}
      {data && <option value={data.other}>{data.other}</option>}
    </>
  );
}

/** City picker for forms, grouped by province. */
export default function CitySelect({ value, onChange, name = "city", label = "City", ...props }) {
  const data = useCities();
  return (
    <FormField label={label} name={name} as="select" value={value} onChange={onChange} {...props}>
      <CityOptions data={data} emptyLabel="Select a city" />
    </FormField>
  );
}
