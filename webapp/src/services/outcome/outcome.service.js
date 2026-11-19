import axios from "axios";
import {authHeader} from '../base.service';

const baseUrl = process.env.REACT_APP_API_URL;

export const outcomeService = {
    getOutcome,
    assignOutcome,
}

// With responseId, the decision on that paper; without, the person's latest.
function getOutcome(event_id, user_id, responseId){
    return axios.get(baseUrl + "/api/v1/outcome?event_id=" +event_id +
    "&user_id=" +user_id + (responseId ? "&response_id=" + responseId : "") ,{
        headers: authHeader()
      })
      .then(function(response){
        return{
            outcome: response.data,
            status: response.status
        };
      })
      .catch(function(error){
          return{
            outcome:null,
            error:
              error.response && error.response.data
              ? error.response.data.message
              : error.message,
            status: error.response && error.response.status
          };
      });
}

// With responseId, the decision is recorded on that paper. notify (true or
// false) says whether to email the person; left out, the server decides.
function assignOutcome(user_id, event_id, outcome, responseId, notify){
  const params = { outcome: outcome, event_id: event_id, user_id: user_id };
  if (responseId) params.response_id = responseId;
  if (notify !== undefined) params.notify = notify;
  return axios
        .post(baseUrl + "/api/v1/outcome", event_id, { 
            "headers": authHeader(),
            "params": params
        })
      .then(function (response){
          return{
              status:response.status,
              outcome: response.data
          }
      })
      .catch(function(error) {
          return {
            message: null,
            error:
              error.response && error.response.data
                ? error.response.data.message
                : error.message
          };
        });
}